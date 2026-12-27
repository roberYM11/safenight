"""Join independent scene ratings to timestamped SafeNight observations."""

from __future__ import annotations

import csv
import io
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import fmean, pstdev
from typing import ClassVar, Final, Literal, NamedTuple, NewType

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from research.preprocessing.prepare_score_research import FACILITIES, MEASUREMENTS, OUTPUT, Observation

STAMP: Final = re.compile(r"\d{4}-\d\d-\d\d[T_ ]\d\d:\d\d:\d\d(?:\.0+)?(?:Z|[+-]\d\d:\d\d)?")
LAT_RANGE: Final = (33, 39)
LON_RANGE: Final = (124, 132)
KST: Final = timezone(timedelta(hours=9))
TIME_FORMAT: Final = "%Y-%m-%d_%H:%M:%S"
REQUIRED: Final = ("sensor_id", "time", "위도", "경도", *MEASUREMENTS, *FACILITIES)
CONTEXT: Final = ("pedestrians_10min", "open_shops_50m", "walk_width_m")
FEATURES: Final = (
    *MEASUREMENTS,
    "소음_변동_근사(dB)",
    *FACILITIES,
    "hour_sin",
    "hour_cos",
)
Method = Literal["photo", "on_site"]
SensorId = NewType("SensorId", str)
Site = tuple[float, float]


class InputError(ValueError):
    """Report the offending file and line without logging any response values."""

    source: str
    line: int
    reason: str

    def __init__(self, source: str, line: int, reason: str) -> None:
        """Identify the offending row while keeping its values private."""
        self.source = source
        self.line = line
        self.reason = reason
        super().__init__(f"{source} line {line}: {reason}")


class Key(NamedTuple):
    """The environment observation time, never the survey submission time."""

    sensor_id: SensorId
    time: str


@dataclass(frozen=True, slots=True)
class Scene:
    """Model predictors and a separately recomputed rule baseline."""

    key: Key
    site: Site
    map_inputs: tuple[float, float]
    features: tuple[float, ...]
    rule: float


class Rating(BaseModel):
    """One blinded rating of one observation by an anonymous participant."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid", str_strip_whitespace=True
    )
    sensor_id: str = Field(min_length=1)
    time: str
    method: Method
    scene_id: str = Field(min_length=1)
    rater_code: str = Field(min_length=1)
    score_0_100: float = Field(ge=0, le=100, allow_inf_nan=False)


@dataclass(frozen=True, slots=True)
class Target:
    """All votes for one scene contribute one target to the study."""

    mean: float
    spread: float
    count: int


@dataclass(frozen=True, slots=True)
class StudyData:
    """One survey method with complete predictors on a single time scale."""

    scenes: tuple[Scene, ...]
    feature_names: tuple[str, ...]
    method: Method | None
    targets: dict[Key, Target]


def _key(sensor: str, time: str, source: str, line: int) -> Key:
    if not sensor.strip() or sensor.strip()[0] in "=+-@":
        raise InputError(source, line, reason="invalid sensor_id")
    if not STAMP.fullmatch(time.strip()):
        raise InputError(source, line, reason="provide an observation timestamp to whole seconds")
    try:
        moment = datetime.fromisoformat(time.strip())
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=KST)
        local = moment.astimezone(KST)
    except (ValueError, OverflowError) as exc:
        raise InputError(source, line, reason="invalid observation timestamp") from exc
    if local.hour not in {0, 1, 2, 22, 23}:
        raise InputError(source, line, reason="expected 22, 23, 00, 01 or 02 hours KST")
    return Key(SensorId(sensor.strip()), local.strftime(TIME_FORMAT))


def _scene(row: dict[str, str], extras: tuple[str, ...], line: int) -> Scene:
    key = _key(row["sensor_id"], row["time"], "observations", line)
    try:
        lat, lon = float(row["위도"]), float(row["경도"])
        high, lux, low, loud, noise, quiet = (float(row[k]) for k in MEASUREMENTS)
        cctv, street, security = (int(row[k]) for k in FACILITIES)
        context = tuple(
            float(row[k]) if k == "walk_width_m" else float(int(row[k])) for k in extras
        )
    except (ValueError, OverflowError) as exc:
        raise InputError(
            source="observations", line=line, reason="missing or invalid measurement or count"
        ) from exc
    if not (
        LAT_RANGE[0] <= lat <= LAT_RANGE[1]
        and LON_RANGE[0] <= lon <= LON_RANGE[1]
        and 0 <= low <= lux <= high
        and math.isfinite(high)
        and 0 <= quiet <= noise <= loud
        and math.isfinite(loud)
        and min(cctv, street, security) >= 0
        and all(math.isfinite(x) and x >= 0 for x in context)
    ):
        raise InputError(
            source="observations",
            line=line,
            reason="check coordinates, ranges and min/mean/max order",
        )
    obs = Observation(lat, lon, high, lux, low, loud, noise, quiet, cctv, street, security)
    angle = math.tau * int(key.time[11:13]) / 24
    features = (
        high,
        lux,
        low,
        loud,
        noise,
        quiet,
        obs.variation,
        cctv,
        street,
        security,
        math.sin(angle),
        math.cos(angle),
        *context,
    )
    return Scene(key, (lat, lon), (lux, noise), features, obs.score())


def _observations(observations: bytes) -> tuple[tuple[Scene, ...], tuple[str, ...]]:
    data = csv.DictReader(io.StringIO(observations.decode("utf-8-sig")), strict=True)
    fields = data.fieldnames or []
    extras = tuple(k for k in CONTEXT if k in fields)
    allowed = set(OUTPUT) | set(CONTEXT)
    if len(set(fields)) != len(fields) or not set(REQUIRED) <= set(fields) <= allowed:
        raise InputError(
            source="observations",
            line=1,
            reason="use the observations template and approved context columns",
        )
    scenes: dict[Key, Scene] = {}
    sensor_locations: dict[SensorId, Site] = {}
    for row in data:
        if None in row or None in row.values():
            raise InputError(
                source="observations", line=data.line_num, reason="wrong number of columns"
            )
        scene = _scene(row, extras, data.line_num)
        if scene.key in scenes:
            raise InputError(
                source="observations", line=data.line_num, reason="duplicate sensor and time"
            )
        if sensor_locations.setdefault(scene.key.sensor_id, scene.site) != scene.site:
            raise InputError(
                source="observations",
                line=data.line_num,
                reason="one sensor has multiple locations",
            )
        scenes[scene.key] = scene
    if not scenes:
        raise InputError(source="observations", line=1, reason="no observations")

    return tuple(scenes[k] for k in sorted(scenes)), (*FEATURES, *extras)


def load_study(observations: bytes, ratings: bytes) -> StudyData:
    """Parse two independent CSVs. Reject ambiguous joins and keep IDs out of X."""
    scenes, names = _observations(observations)
    keys = {s.key for s in scenes}
    survey = csv.DictReader(io.StringIO(ratings.decode("utf-8-sig")), strict=True)
    if sorted(survey.fieldnames or []) != sorted(Rating.model_fields):
        raise InputError(source="ratings", line=1, reason="use the independent ratings template")
    method: Method | None = None
    by_id: dict[str, Key] = {}
    by_key: dict[Key, str] = {}
    votes: dict[Key, dict[str, float]] = defaultdict(dict)
    for record in survey:
        line = survey.line_num
        try:
            rating = Rating.model_validate(record)
        except ValidationError as exc:
            raise InputError(
                source="ratings", line=line, reason="invalid method, identifier or 0-100 rating"
            ) from exc
        key = _key(rating.sensor_id, rating.time, "ratings", line)
        if key not in keys:
            raise InputError(
                source="ratings",
                line=line,
                reason="no matching observation for this sensor and time",
            )
        if method is not None and method != rating.method:
            raise InputError(
                source="ratings", line=line, reason="separate photo and on_site studies"
            )
        method = rating.method
        if (
            by_id.setdefault(rating.scene_id, key) != key
            or by_key.setdefault(key, rating.scene_id) != rating.scene_id
        ):
            raise InputError(
                source="ratings",
                line=line,
                reason="one scene must correspond to exactly one observation",
            )
        if rating.rater_code in votes[key]:
            raise InputError(source="ratings", line=line, reason="duplicate rater for this scene")
        votes[key][rating.rater_code] = rating.score_0_100

    targets = {k: Target(fmean(v.values()), pstdev(v.values()), len(v)) for k, v in votes.items()}
    return StudyData(scenes, names, method, targets)
