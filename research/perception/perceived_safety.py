"""Compare the fixed SafeNight rule with direct and residual perception regressors."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, NamedTuple, TypedDict

import numpy as np
import sklearn
import typer
from pydantic import BaseModel
from safenight_backend.rf.sklearn_api import GroupKFold
from safenight_backend.rf.training import forest

from research.perception.perception_inputs import InputError, Scene, SensorId, StudyData, load_study
from research.preprocessing.prepare_score_research import DATA, digest

if TYPE_CHECKING:
    from collections.abc import Sequence

DEFAULT_DATA: Final = Path(DATA, "score_research.csv")
RATINGS_TEMPLATE: Final = DATA / "templates/ratings.csv"
MIN_SITES: Final = 2
MAX_FOLDS: Final = 5
SCORE_SPAN: Final = 10
NAMES: Final = ("rule", "direct_rf", "residual_rf", "mean_shift")


class SnapshotDigest(BaseModel):
    """Only the digest is required when checking the bundled input."""

    output_sha256: str


class ErrorMetrics(TypedDict):
    """Each location has equal weight across its rated observations."""

    mae: float
    rmse: float


class Overlap(TypedDict):
    """How often two means conceal different rule scores across sensors."""

    distinct_mean_pairs: int
    pairs_seen_at_multiple_sensors: int
    multi_sensor_pairs_spanning_10_points: int


def _overlap(scenes: Sequence[Scene]) -> Overlap:
    """Group by the exact mean lux and mean dB seen by the bundled map RF."""
    groups: dict[tuple[float, float], list[tuple[SensorId, float]]] = defaultdict(list)
    for scene in scenes:
        groups[scene.map_inputs].append((scene.key.sensor_id, scene.rule))
    shared = [
        [score for _, score in group]
        for group in groups.values()
        if len({sensor for sensor, _ in group}) > 1
    ]
    return Overlap(
        distinct_mean_pairs=len(groups),
        pairs_seen_at_multiple_sensors=len(shared),
        multi_sensor_pairs_spanning_10_points=sum(
            max(scores) - min(scores) >= SCORE_SPAN for scores in shared
        ),
    )


class Summary(TypedDict):
    """Public run metadata without individual votes or participant codes."""

    status: Literal["labels_unavailable", "insufficient_sites", "evaluated"]
    method: str | None
    observations: int
    map_input_overlap: Overlap
    sites: int
    ratings: int
    rated_observations: int
    rated_sites: int
    folds: int
    features: tuple[str, ...]
    observations_sha256: str
    ratings_sha256: str
    sklearn_version: str
    metrics: dict[str, ErrorMetrics] | None
    mean_shift_diagnostic: ErrorMetrics | None
    unrated_predictions: int


class Prediction(NamedTuple):
    """Two predictions plus the signed adjustment before clipping."""

    direct_rf: float
    predicted_residual: float
    residual_rf: float
    mean_shift: float


class Estimate(NamedTuple):
    """A held-out estimate has a fold number. An unlabelled estimate has none."""

    scene: Scene
    prediction: Prediction
    fold: int | None


def _predict(study: StudyData, train: Sequence[Scene], test: Sequence[Scene]) -> list[Prediction]:
    """Fit B directly to the ratings and C to the ratings minus the fixed rule."""
    x = np.asarray([s.features for s in train], dtype=np.float64)
    y = np.asarray([study.targets[s.key].mean for s in train], dtype=np.float64)
    base = np.asarray([s.rule for s in train], dtype=np.float64)
    x_test = np.asarray([s.features for s in test], dtype=np.float64)
    direct = forest().fit(x, y).predict(x_test)
    residual = y - base
    correction = forest().fit(x, residual).predict(x_test)
    # How much can a single intercept fix without learning any scene-specific adjustment?
    shift = float(residual.mean())
    return [
        Prediction(
            direct.item(i),
            correction.item(i),
            min(100.0, max(0.0, s.rule + correction.item(i))),
            min(100.0, max(0.0, s.rule + shift)),
        )
        for i, s in enumerate(test)
    ]


def _heldout(study: StudyData, rated: list[Scene], folds: int) -> list[Estimate]:
    """Keep every hour at a coordinate in the same fold for all three methods."""
    site_id = {site: i for i, site in enumerate(sorted({s.site for s in rated}))}
    groups = np.asarray([site_id[s.site] for s in rated], dtype=np.int64)
    x = np.asarray([s.features for s in rated], dtype=np.float64)
    rows: list[Estimate] = []
    for fold, (train, test) in enumerate(GroupKFold(folds).split(x, groups=groups), 1):
        training = [rated[train.item(i)] for i in range(len(train))]
        testing = [rated[test.item(i)] for i in range(len(test))]
        predictions = _predict(study, training, testing)
        rows.extend(Estimate(s, p, fold) for s, p in zip(testing, predictions, strict=True))
    return rows


def _metrics(study: StudyData, rows: list[Estimate]) -> dict[str, ErrorMetrics]:
    """Average absolute and squared errors by site before combining sites."""
    visits = Counter(row.scene.site for row in rows)
    weights = np.asarray([1 / visits[row.scene.site] for row in rows])
    y = np.asarray([study.targets[r.scene.key].mean for r in rows])
    estimates = np.asarray(
        [
            (
                r.scene.rule,
                r.prediction.direct_rf,
                r.prediction.residual_rf,
                r.prediction.mean_shift,
            )
            for r in rows
        ]
    )
    errors = estimates - y[:, None]
    mae = np.asarray(np.average(np.abs(errors), axis=0, weights=weights), dtype=np.float64)
    mse = np.asarray(np.average(errors**2, axis=0, weights=weights), dtype=np.float64)
    return {
        name: ErrorMetrics(mae=mae.item(i), rmse=math.sqrt(mse.item(i)))
        for i, name in enumerate(NAMES)
    }


def _write_rows(path: Path, study: StudyData, rows: list[Estimate], *, evaluated: bool) -> None:
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        scores = ("rule", *Prediction._fields)
        truth = ("fold", "n_ratings", "rating_sd", "observed") if evaluated else ()
        writer.writerow(("sensor_id", "time", *truth, *scores))
        for scene, prediction, fold in rows:
            if evaluated:
                target = study.targets[scene.key]
                writer.writerow(
                    (
                        *scene.key,
                        fold,
                        target.count,
                        target.spread,
                        target.mean,
                        scene.rule,
                        *prediction,
                    )
                )
            else:
                writer.writerow((*scene.key, scene.rule, *prediction))


def run_study(
    observations: Path,
    ratings: Path,
    out: Path | None = None,
    *,
    predict_unrated: bool = False,
) -> Summary:
    """Evaluate only independently rated scenes. Never change the map or generate labels."""
    raw, responses = observations.read_bytes(), ratings.read_bytes()
    if observations.resolve() == DEFAULT_DATA.resolve():
        manifest = SnapshotDigest.model_validate_json(
            (DATA / "score_research.provenance.json").read_bytes()
        )
        if digest(raw) != manifest.output_sha256:
            raise InputError(
                source="observations", line=1, reason="snapshot does not match its manifest"
            )
    study = load_study(raw, responses)
    rated = [s for s in study.scenes if s.key in study.targets]
    sites = len({s.site for s in rated})
    summary: Summary = {
        "status": "insufficient_sites" if rated else "labels_unavailable",
        "method": study.method,
        "observations": len(study.scenes),
        "map_input_overlap": _overlap(study.scenes),
        "sites": len({s.site for s in study.scenes}),
        "ratings": sum(t.count for t in study.targets.values()),
        "rated_observations": len(rated),
        "rated_sites": sites,
        "folds": 0,
        "features": study.feature_names,
        "observations_sha256": digest(raw),
        "ratings_sha256": digest(responses),
        "sklearn_version": sklearn.__version__,
        "metrics": None,
        "mean_shift_diagnostic": None,
        "unrated_predictions": 0,
    }
    heldout: list[Estimate] = []
    unrated: list[Estimate] = []
    if sites >= MIN_SITES:
        folds = min(MAX_FOLDS, sites)
        heldout = _heldout(study, rated, folds)
        metrics = _metrics(study, heldout)
        summary["mean_shift_diagnostic"] = metrics.pop("mean_shift")
        summary.update(status="evaluated", folds=folds, metrics=metrics)
        if predict_unrated:
            pending = [s for s in study.scenes if s.key not in study.targets]
            if pending:
                predictions = _predict(study, rated, pending)
                unrated = [Estimate(s, p, None) for s, p in zip(pending, predictions, strict=True)]
                summary["unrated_predictions"] = len(unrated)
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
        if heldout:
            _write_rows(out / "heldout.csv", study, heldout, evaluated=True)
        if unrated:
            _write_rows(out / "unrated.csv", study, unrated, evaluated=False)
        _ = (out / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    return summary


def main(
    observations: Path = DEFAULT_DATA,
    ratings: Path = RATINGS_TEMPLATE,
    out: Path | None = None,
    *,
    predict_unrated: bool = False,
) -> None:
    """Compare the rule, direct RF and residual RF. Use a new output directory per run."""
    if predict_unrated and out is None:
        msg = "--predict-unrated requires --out"
        raise typer.BadParameter(msg)
    try:
        summary = run_study(observations, ratings, out, predict_unrated=predict_unrated)
    except (ValueError, OSError, csv.Error) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    typer.run(main)
