"""Check the survey pipeline with synthetic ratings confined to pytest's temporary directory."""

from __future__ import annotations

import csv
import json
from typing import TYPE_CHECKING, Final

import pytest
from research.perception.perceived_safety import run_study
from research.preprocessing.prepare_score_research import DATA, FACILITIES, MEASUREMENTS

if TYPE_CHECKING:
    from pathlib import Path

HEADER: Final = ",".join(("sensor_id", "time", "위도", "경도", *MEASUREMENTS, *FACILITIES))
OBSERVATIONS: Final = (
    HEADER + "\n"
    "A,2025-10-12_00:07:00,37.5,127,0,0,0,40,40,40,0,0,0\n"
    "A,2025-10-12_01:07:00,37.5,127,0,0,0,40,40,40,0,0,0\n"
    "B,2025-10-12_00:07:00,37.6,127,300,300,300,40,40,40,4,0,0\n"
    "C,2025-10-12_00:07:00,37.7,127,100,100,100,40,40,40,1,0,0\n"
)
RATINGS: Final = "sensor_id,time,method,scene_id,rater_code,score_0_100\n"
FIRST: Final = "A,2025-10-12_00:07:00,photo,A0,private01,90\n"
SITE_A: Final = (
    FIRST
    # This UTC timestamp is the same observation as FIRST in Seoul.
    + "A,2025-10-11T15:07:00+00:00,photo,A0,private02,100\n"
    + "A,2025-10-12_01:07:00,photo,A1,private01,95\n"
)
SITE_B: Final = "B,2025-10-12_00:07:00,photo,B0,private02,0\n"


def inputs(folder: Path, responses: str) -> tuple[Path, Path]:
    observations = folder / "observations.csv"
    ratings = folder / "ratings.csv"
    _ = observations.write_text(OBSERVATIONS, encoding="utf-8")
    _ = ratings.write_text(RATINGS + responses, encoding="utf-8")
    return observations, ratings


def test_rule_values_in_actual_archive_do_not_substitute_for_survey_data(
    tmp_path: Path,
) -> None:
    _, ratings = inputs(tmp_path, "")
    out = tmp_path / "result"
    report = run_study(DATA / "score_research.csv", ratings, out)
    assert report["observations"] == 3230
    assert report["status"] == "labels_unavailable"
    assert report["ratings"] == 0
    assert "safety_index" not in report["features"]
    assert report["metrics"] is None
    assert json.loads((out / "summary.json").read_text())["status"] == "labels_unavailable"
    assert not (out / "heldout.csv").exists()


def test_two_sensors_at_one_site_cannot_form_a_location_holdout(tmp_path: Path) -> None:
    obs, ratings = inputs(tmp_path, SITE_A + SITE_B)
    _ = obs.write_text(OBSERVATIONS.replace("37.6", "37.5"), encoding="utf-8")
    report = run_study(obs, ratings)
    assert report["status"] == "insufficient_sites"
    assert report["rated_sites"] == 1
    assert report["metrics"] is None


def test_shared_folds_signed_corrections_and_site_weighting(tmp_path: Path) -> None:
    # Each fold learns from one site. At site A the residual is +30, at B it is -100.
    observations, ratings = inputs(tmp_path, SITE_A + SITE_B)
    out = tmp_path / "result"
    report = run_study(observations, ratings, out, predict_unrated=True)
    assert report["status"] == "evaluated"
    assert report["ratings"] == 4
    assert report["rated_observations"] == 3
    assert report["rated_sites"] == report["folds"] == 2
    assert report["unrated_predictions"] == 1

    with (out / "heldout.csv").open(encoding="utf-8-sig", newline="") as source:
        a0, a1, b = sorted(csv.DictReader(source), key=lambda r: (r["sensor_id"], r["time"]))
    assert [a0["sensor_id"], a1["sensor_id"], b["sensor_id"]] == ["A", "A", "B"]
    assert a0["fold"] == a1["fold"] != b["fold"]
    assert int(a0["n_ratings"]) == 2
    assert float(a0["observed"]) == 95
    assert float(a0["rating_sd"]) == 5
    assert float(a0["rule"]) == 65
    assert float(a0["direct_rf"]) == 0
    assert float(a0["predicted_residual"]) == -100
    assert float(a0["residual_rf"]) == 0
    assert float(b["predicted_residual"]) == 30
    assert float(b["residual_rf"]) == 100

    # Both sites get half the weight, even though A has more times and more ratings.
    metrics = report["metrics"]
    assert metrics is not None
    assert metrics["rule"]["mae"] == pytest.approx((30 + 100) / 2)
    assert metrics["direct_rf"]["mae"] == pytest.approx(95)
    assert metrics["residual_rf"]["mae"] == pytest.approx((95 + 100) / 2)
    assert metrics["residual_rf"]["rmse"] == pytest.approx(((95**2 + 100**2) / 2) ** 0.5)

    with (out / "unrated.csv").open(encoding="utf-8-sig", newline="") as source:
        [unrated] = list(csv.DictReader(source))
    assert unrated["sensor_id"] == "C"
    assert "observed" not in unrated
    assert all(b"private0" not in path.read_bytes() for path in out.iterdir() if path.is_file())


@pytest.mark.parametrize(
    "extra",
    [
        FIRST,
        SITE_B.replace("photo", "on_site"),
        SITE_B.replace("00:07", "23:07"),
        SITE_B.replace("B0", "A0"),
        SITE_B.replace(",0\n", ",NaN\n"),
        SITE_B.replace(",0\n", ",101\n"),
    ],
    ids=[
        "duplicate-rater",
        "mixed-methods",
        "unmatched-time",
        "reused-scene",
        "nan",
        "range",
    ],
)
def test_invalid_ratings_cannot_enter_the_study(tmp_path: Path, extra: str) -> None:
    with pytest.raises(ValueError, match="."):
        run_study(*inputs(tmp_path, FIRST + extra))


def test_baseline_and_competing_models_ignore_archived_targets(tmp_path: Path) -> None:
    observations, ratings = inputs(tmp_path, SITE_A + SITE_B)
    before = run_study(observations, ratings)
    rows = OBSERVATIONS.splitlines()
    _ = observations.write_text(
        rows[0]
        + ",safety_index,소음_변동_근사(dB)\n"
        + "".join(row + ",1,999\n" for row in rows[1:]),
        encoding="utf-8",
    )
    after = run_study(observations, ratings)
    assert after["metrics"] == before["metrics"]
    assert after["mean_shift_diagnostic"] == before["metrics"]["residual_rf"]
    assert len(after["features"]) == 12
    assert not {"safety_index", "score_0_100", "sensor_id", "rater_code"}.intersection(
        after["features"]
    )


def test_only_predefined_optional_measurements_can_enter_features(tmp_path: Path) -> None:
    observations, ratings = inputs(tmp_path, SITE_A + SITE_B)
    rows = OBSERVATIONS.splitlines()
    _ = observations.write_text(
        rows[0]
        + ",walk_width_m,open_shops_50m,pedestrians_10min\n"
        + "".join(row + ",2.5,4,12\n" for row in rows[1:]),
        encoding="utf-8",
    )
    report = run_study(observations, ratings)
    assert report["features"][-3:] == ("pedestrians_10min", "open_shops_50m", "walk_width_m")
    _ = observations.write_text(observations.read_text().replace("walk_width_m", "score_0_100"))
    with pytest.raises(ValueError, match="context"):
        run_study(observations, ratings)


def test_rating_template_matches_release_summary() -> None:
    observed = run_study(DATA / "score_research.csv", DATA / "templates/ratings.csv")
    recorded = json.loads((DATA.parents[1] / "docs/evidence/perception-status.json").read_text())
    assert observed["map_input_overlap"] == recorded["map_input_overlap"]
    assert observed["map_input_overlap"]["multi_sensor_pairs_spanning_10_points"] == 119
    assert observed["observations_sha256"] == recorded["observations_sha256"]
    assert observed["ratings_sha256"] == recorded["ratings_sha256"]
    assert recorded["metrics"] is None and recorded["ratings"] == 0
