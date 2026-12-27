"""Refit the README comparisons on the map's frozen sensor split, without publishing a model."""

import csv
import json
import platform
from pathlib import Path

import numpy as np
from safenight_backend.rf.training import forest

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = {
    "조도 최대(lux)",
    "조도 평균(lux)",
    "조도 최소(lux)",
    "소음 최대(dB)",
    "소음 평균(dB)",
    "소음 최소(dB)",
    "소음_변동_근사(dB)",
    "CCTV_개수_25m",
    "가로등_개수_25m",
    "보안등_개수_25m",
}


def records(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def compare():
    data = records("research/data/score_research.csv")
    reference = records("backend/data/training/environment_proxy.csv")
    manifest = json.loads(
        (ROOT / "cloud/app/server/data/manifest.json").read_text(encoding="utf-8")
    )
    train, test = set(manifest["train_groups"]), set(manifest["test_groups"])
    if train & test or train | test != {row["sensor_id"] for row in reference}:
        raise ValueError("Sensor split does not match the map snapshot")

    # Preserve the training snapshot's row order and six-decimal targets.
    by_key = {(row["sensor_id"], row["time"]): row for row in data}
    keys = [(row["sensor_id"], row["time"]) for row in reference]
    if (
        len(by_key) != len(data)
        or len(set(keys)) != len(keys)
        or by_key.keys() != set(keys)
    ):
        raise ValueError("Expected a one-to-one match on sensor and observation time")
    rows = [by_key[key] for key in keys]
    y = np.array([float(row["safety_index"]) for row in reference])
    np.testing.assert_allclose(
        [float(row["safety_index"]) for row in rows], y, rtol=0, atol=5e-7
    )
    held_out = np.array([key[0] in test for key in keys])
    print(
        f"학습 {len(train)}곳 {sum(~held_out)}건 / 평가 {len(test)}곳 {sum(held_out)}건"
    )

    # The published result table lists each feature set in training order.
    comparisons = records("docs/evidence/map-feature-comparison.csv")
    if not comparisons:
        raise ValueError("The comparison table is empty")
    sizes = (int(sum(~held_out)), int(sum(held_out)))
    # Keep the original table intact. The Linux refit is recorded separately.
    saved_by_input = {row["inputs"]: float(row["MAE"]) for row in comparisons}
    if platform.system() == "Linux" and platform.machine() == "x86_64":
        recorded = records("docs/notebook-results/linux-x86_64/map-feature-comparison.csv")
        linux = {row["inputs"]: float(row["MAE"]) for row in recorded}
        if linux.keys() != saved_by_input.keys():
            raise ValueError("Reference tables list different input sets")
        saved_by_input = linux
    errors, expected = [], []
    for result in comparisons:
        if (int(result["train_rows"]), int(result["test_rows"])) != sizes:
            raise ValueError("Observation counts differ from the published split")
        label = result["inputs"]
        if label == "학습 중앙값":
            prediction = np.median(y[~held_out])
        else:
            names = label.split(" + ")
            if not set(names) <= ALLOWED:
                raise ValueError(f"Unexpected input column in {label}")
            x = np.array([[float(row[key]) for key in names] for row in rows])
            model = forest()
            model.fit(x[~held_out], y[~held_out])
            prediction = model.predict(x[held_out])
        error = np.mean(np.abs(y[held_out] - prediction))
        saved = saved_by_input[label]
        errors.append(error)
        expected.append(saved)
        print(f"{error:.6f}점  기록 {saved:.6f}점  {label}")

    np.testing.assert_allclose(errors, expected, rtol=0, atol=0.00005)
    for result, error in zip(comparisons, errors, strict=True):
        if f"{error:.2f}" != f"{float(result['MAE']):.2f}":
            raise ValueError(f"README score changed for {result['inputs']}")


if __name__ == "__main__":
    compare()
