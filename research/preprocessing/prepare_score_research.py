#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Run with Python 3.11+ or uv run research/preprocessing/prepare_score_research.py [original-source-directory]
"""Rebuild the 2025 research cohort, checking every row against the map snapshot."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypedDict

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

DATA: Final = Path(__file__).resolve().parents[1] / "data"
PROXY: Final = DATA.parents[1] / "backend/data/training/environment_proxy.csv"
MEASUREMENTS: Final = (
    "조도 최대(lux)",
    "조도 평균(lux)",
    "조도 최소(lux)",
    "소음 최대(dB)",
    "소음 평균(dB)",
    "소음 최소(dB)",
)
FACILITIES: Final = ("CCTV_개수_25m", "가로등_개수_25m", "보안등_개수_25m")
IDENTITY: Final = ("raw_index", "sensor_id", "time", "위도", "경도")
INPUT: Final = (*IDENTITY, *MEASUREMENTS, *FACILITIES)
OUTPUT: Final = (*IDENTITY, *MEASUREMENTS, "소음_변동_근사(dB)", *FACILITIES, "safety_index")


class Manifest(TypedDict):
    """Digests of the frozen 2025 files."""

    sources: dict[str, str]
    inputs_sha256: str
    map_sha256: str
    output_sha256: str


class SnapshotError(Exception):
    """A frozen source or an observation disagrees with its reference."""

    def __init__(self, detail: str) -> None:
        """Keep the source mismatch available to test and CLI callers."""
        super().__init__(detail)
        self.detail: str = detail


def digest(data: bytes) -> str:
    """Return the byte digest used by the cohort manifest."""
    return hashlib.sha256(data).hexdigest()


def project_source(directory: Path, sources: Mapping[str, str]) -> bytes:
    """Use original row indices to recover units. Keep only historical facility counts."""
    for name, expected in sources.items():
        if digest((directory / name).read_bytes()) != expected:
            raise SnapshotError(detail=f"Unexpected archive file {name}")
    with (directory / "SDot_and_Loc.csv").open(encoding="utf-8-sig", newline="") as locations:
        index = {
            int(row[""]): (row["level_2"], row["위도"], row["경도"])
            for row in csv.DictReader(locations)
        }

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(INPUT)
    with (
        (directory / "raw_sdot.csv").open(encoding="cp949", newline="") as original,
        (directory / "test_SDOT_ALL.csv").open(encoding="utf-8-sig", newline="") as archive,
    ):
        rows = csv.reader(original)
        header = next(rows)
        columns = [header.index(name) for name in ("시리얼", "측정시간", *MEASUREMENTS)]
        facilities = csv.DictReader(archive)
        # The six extra fields follow the last header. Never shift the first columns.
        for i, raw in enumerate(rows):
            if len(raw) < len(header) or any(raw[len(header) :]):
                raise SnapshotError(detail=f"Unexpected columns in raw row {i}")
            if i not in index:
                continue
            sensor, time, *measured = (raw[j] for j in columns)
            linked = next(facilities)
            key = (time.replace("_", " "), linked["위도"], linked["경도"])
            if index[i] != key or linked["level_2"] != key[0]:
                raise SnapshotError(detail=f"Misaligned facility records at raw row {i}")
            writer.writerow(
                (i, sensor, time, *key[1:], *measured, *(linked[k] for k in FACILITIES))
            )
        if next(facilities, None) is not None:
            raise SnapshotError(detail="Unmatched facility rows")
    return output.getvalue().encode()


@dataclass(frozen=True, slots=True)
class Observation:
    """A measurement and its historical 25 m facility counts."""

    lat: float
    lon: float
    lux_max: float
    lux: float
    lux_min: float
    noise_max: float
    noise: float
    noise_min: float
    cctv: int
    street: int
    security: int

    @property
    def variation(self) -> float:
        """Approximate noise variation using a quarter of the observed range."""
        return (self.noise_max - self.noise_min) / 4

    def score(self) -> float:
        """Apply the original environmental rule to corrected values at full precision."""
        n = self.noise
        illumination = max(0, 100 - self.lux / 3)
        quiet, loud = 40, 70
        if n < quiet:
            noise = 100 - 2.5 * n
        elif n <= loud:
            noise = (n - quiet) * 20 / (loud - quiet)
        else:
            noise = min(100, 20 + (n - loud) * 2)
        traffic = 50 if n == 0 else max(0, 50 - 100 * self.variation / (n + 1e-5))
        protection = (
            0.25 * min(100, 25 * self.cctv)
            + 0.15 * min(100, 20 * self.street)
            + 0.05 * min(100, 30 * self.security)
        )
        risk = 0.30 * illumination + 0.15 * noise + 0.10 * traffic - protection
        return 100 - min(50, max(0, risk))


def observations(source: bytes) -> Iterator[tuple[int, str, str, Observation]]:
    """Read only verified original fields. Exclude missing values and invalid coordinates."""
    rows = csv.reader(io.StringIO(source.decode()))
    if tuple(next(rows)) != INPUT:
        raise SnapshotError(detail="Unrecognized research input schema")
    south, north, west, east = 33, 39, 124, 132
    for index, sensor, time, lat, lon, *values in rows:
        if not all(values[:6]) or not (south <= float(lat) <= north and west <= float(lon) <= east):
            continue
        maximum, lux, minimum, high, noise, low = map(float, values[:6])
        cctv, street, security = map(int, values[6:])
        if not (
            0 <= minimum <= lux <= maximum
            and 0 <= low <= noise <= high
            and math.isfinite(maximum)
            and math.isfinite(high)
            and min(cctv, street, security) >= 0
        ):
            raise SnapshotError(detail=f"Invalid measurements at raw row {index}")
        yield (
            int(index),
            sensor,
            time,
            Observation(
                float(lat),
                float(lon),
                maximum,
                lux,
                minimum,
                high,
                noise,
                low,
                cctv,
                street,
                security,
            ),
        )


def build(source: bytes, proxy: Iterable[str]) -> bytes:
    """Collapse exact repeats and require a one-to-one match with the corrected map rows."""
    keyed: dict[tuple[str, str], tuple[int, Observation]] = {}
    for index, sensor, time, obs in observations(source):
        _, previous = keyed.setdefault((sensor, time), (index, obs))
        if obs != previous:
            raise SnapshotError(detail=f"Conflicting observations for {sensor} at {time}")

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(OUTPUT)
    for row in csv.DictReader(proxy):
        key = row["sensor_id"], row["time"]
        match = keyed.pop(key, None)
        if match is None:
            raise SnapshotError(detail=f"Missing or repeated map key {key}")
        index, obs = match
        expected = tuple(float(row[k]) for k in ("lat", "lon", "lux", "noise_db"))
        if (obs.lat, obs.lon, obs.lux, obs.noise) != expected or not math.isclose(
            obs.score(),
            float(row["safety_index"]),
            rel_tol=0,
            abs_tol=5.01e-7,
        ):
            raise SnapshotError(detail=f"Map inputs or target disagree at {key}")
        writer.writerow(
            (
                index,
                *key,
                obs.lat,
                obs.lon,
                obs.lux_max,
                obs.lux,
                obs.lux_min,
                obs.noise_max,
                obs.noise,
                obs.noise_min,
                obs.variation,
                obs.cctv,
                obs.street,
                obs.security,
                obs.score(),
            )
        )
    if keyed:
        raise SnapshotError(detail=f"{len(keyed)} measurements have no corresponding map key")
    return output.getvalue().encode()


def main() -> None:
    """Verify frozen digests before writing any files."""
    paths = sys.argv[1:]
    if len(paths) > 1:
        usage = "Usage: prepare_score_research.py [original-source-directory]"
        raise SystemExit(usage)
    document = (DATA / "score_research.provenance.json").read_text(encoding="utf-8")
    manifest = Manifest(**json.loads(document))
    inputs = DATA / "score_inputs.csv"
    source = project_source(Path(paths[0]), manifest["sources"]) if paths else inputs.read_bytes()
    if (
        digest(source) != manifest["inputs_sha256"]
        or digest(PROXY.read_bytes()) != manifest["map_sha256"]
    ):
        raise SnapshotError(detail="Unexpected source snapshot")
    with PROXY.open(encoding="utf-8", newline="") as proxy:
        result = build(source, proxy)
    if digest(result) != manifest["output_sha256"]:
        raise SnapshotError(detail="Calculated rows differ from the fixed reference")
    if paths:
        _ = inputs.write_bytes(source)
    _ = (DATA / "score_research.csv").write_bytes(result)


if __name__ == "__main__":
    main()
