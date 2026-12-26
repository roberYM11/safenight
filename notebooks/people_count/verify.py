"""미리 학습된 YOLOX-Tiny의 전체 화면 인식과 확대 인식을 같은 영상으로 비교한다."""

import argparse
import csv
import hashlib
from collections import Counter
from statistics import mean
from urllib.request import urlopen
from zipfile import ZipFile

from count import (
    MODEL,
    MODEL_SHA,
    MODEL_URL,
    ROOT,
    Detector,
    analyze,
    check_file,
    save,
    summarize,
)

BASE = "https://motchallenge.net/"
LABELS = MODEL.parent / "MOT17Labels.zip"
SCENES = {
    "04": (175, "86ffb62df113b497e460ebe4684e5be9e0c2101f2734445b9c8430de0a0da4c6"),
    "10": (109, "3290143c18fb9c20db1bbbbdf67b1c6514a32751493ef94da20bf673de237fb1"),
}


def ensure(path, url, digest):
    if path.exists():
        check_file(path, digest)
        return
    with urlopen(url, timeout=90) as source:
        data = source.read(30_000_000)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{path.name}의 출처 또는 버전이 달라 저장하지 않았습니다.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(data)


def reference(scene):
    with ZipFile(LABELS) as archive:
        lines = archive.read(f"train/MOT17-{scene}-DPM/gt/gt.txt").decode().splitlines()
    return Counter(int(r[0]) for r in csv.reader(lines) if r[6:8] == ["1", "1"])


def scores(rows):
    stats = summarize(rows)
    stats["mean_reference"] = mean(r["reference"] for r in rows)
    for k in ("full", "tiled"):
        stats[k + "_mae"] = mean(abs(r[k] - r["reference"]) for r in rows)
        stats[k + "_under"] = sum(r[k] < r["reference"] for r in rows)
    return stats


def evaluate():
    ensure(
        LABELS,
        BASE + "data/MOT17Labels.zip",
        "0aa79322e91583369f42f17c4d79a0b145380d8732487bba59272048dc82b2b9",
    )
    detector = Detector()
    for scene, (n, digest) in SCENES.items():
        name = f"MOT17-{scene}-DPM-raw.webm"
        path = MODEL.parent / name
        ensure(path, BASE + "sequenceVideos/" + name, digest)
        rows = analyze(path, detector)
        ref = reference(scene)
        if [r["frame"] for r in rows] != list(range(1, 6 * n + 1, 6)) or any(
            r["tiled"] is None for r in rows
        ):
            raise ValueError("평가할 프레임이 공식 자료와 맞지 않습니다.")
        for r in rows:
            r["reference"] = ref[r["frame"]]
        print(scene, scores(rows))
        save(rows, ROOT / "examples" / f"MOT17-{scene}.csv", "w")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true", help="공개 표본 2개 재평가")
    args = parser.parse_args()
    ensure(MODEL, MODEL_URL, MODEL_SHA)
    print("모델 확인 완료")
    if args.evaluate:
        evaluate()
