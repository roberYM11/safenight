"""Regression tests for recovering the archive and joining the map cohort."""

from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING, Final

import pytest
from research.preprocessing.prepare_score_research import (
    DATA,
    FACILITIES,
    INPUT,
    MEASUREMENTS,
    PROXY,
    SnapshotError,
    build,
    digest,
    project_source,
)

if TYPE_CHECKING:
    from pathlib import Path

HEADER: Final = ",".join(INPUT) + "\n"
OBS: Final = "0,S,2025-10-12_00:07:00,37.5,127,172,171,171,52,50,49,0,0,0\n"
MAP_HEADER: Final = "sensor_id,time,lat,lon,lux,noise_db,safety_index\n"
TARGET: Final = "S,2025-10-12_00:07:00,37.5,127,171,50,81.25\n"


def test_raw_header_selects_lux_and_noise_despite_extra_fields(tmp_path: Path) -> None:
    # Given a short header, six trailing empty fields, and misleading old input and target.
    raw = tmp_path / "raw_sdot.csv"
    loc = tmp_path / "SDot_and_Loc.csv"
    old = tmp_path / "test_SDOT_ALL.csv"
    _ = raw.write_text(
        "시리얼,측정시간," + ",".join(MEASUREMENTS) + ",진동\n"
        "S,2025-10-12_00:07:00,172,171,171,52,50,49,0.02,,,,,,\n",
        encoding="cp949",
    )
    _ = loc.write_text(",level_2,위도,경도\n0,2025-10-12 00:07:00,37.5,127\n", encoding="utf-8")
    _ = old.write_text(
        "level_2,위도,경도,조도 평균(lux),소음 평균(dB),safety_index,"
        + ",".join(FACILITIES)
        + "\n2025-10-12 00:07:00,37.5,127,50,20,62.5,0,0,0\n",
        encoding="utf-8",
    )
    files = {f.name: digest(f.read_bytes()) for f in (raw, loc, old)}
    # When the archive is projected by header and original row.
    projected = project_source(tmp_path, files)
    # Then only the true measurements and linked facility counts survive.
    assert projected == (HEADER + OBS).encode()


def test_collapses_matching_keys_and_excludes_unusable_observations() -> None:
    # Given one exact repeat, one missing lux value and one swapped location.
    source = (
        HEADER
        + OBS
        + OBS.replace("0,S", "1,S")
        + OBS.replace("172,171", ",171")
        + OBS.replace("37.5,127", "127,37.5")
    )
    # When matching the valid row to a rounded rule target.
    data = build(source.encode(), [MAP_HEADER, TARGET])
    # Then a single row retains the unrounded score.
    [row] = list(csv.DictReader(io.StringIO(data.decode())))
    assert float(row["safety_index"]) == pytest.approx(81.24999997, abs=1e-10)


def test_conflicting_repetition_stops_the_build() -> None:
    # Given a repeated sensor and time with a different maximum.
    source = HEADER + OBS + OBS.replace("172", "173")
    # When duplicate keys disagree, then no replacement is silently accepted.
    with pytest.raises(SnapshotError, match="Conflicting observations"):
        build(source.encode(), [MAP_HEADER, TARGET])


def test_rejects_old_target_for_corrected_inputs() -> None:
    # Given a label calculated from the old shifted fields.
    old = TARGET.replace("81.25", "62.5")
    # When recomputing the rule, then an incompatible target must fail the join.
    with pytest.raises(SnapshotError, match="target disagree"):
        build((HEADER + OBS).encode(), [MAP_HEADER, old])


def test_bundled_historical_cohort_reproduces_the_notebook_input() -> None:
    # Given the narrow historical projection and the independently frozen map snapshot.
    source = (DATA / "score_inputs.csv").read_bytes()
    # When reconstructing the whole cohort.
    with PROXY.open(encoding="utf-8", newline="") as proxy:
        result = build(source, proxy)
    # Then the CSV used by the notebook is reproduced byte for byte.
    assert result == (DATA / "score_research.csv").read_bytes()
