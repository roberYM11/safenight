"""사진·정속 영상에서 프레임별 사람 수만 센다. 사람별 식별 정보는 만들지 않는다."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

import cv2
import numpy as np
import onnxruntime as ort

MODEL_URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx"
MODEL_SHA = "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"
ROOT = Path(__file__).resolve().parent
MODEL = ROOT / ".cache" / "yolox_tiny.onnx"


def check_file(path, expected):
    with Path(path).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"지정한 실험 파일과 내용이 다릅니다. {Path(path).name}")


class Detector:
    def __init__(self, model_path=MODEL):
        check_file(model_path, MODEL_SHA)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.model = ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        # YOLOX 출력의 각 행에 해당하는 격자 위치와 축척
        self.grid = np.array(
            [(x, y, s) for s in (8, 16, 32) for y in range(416 // s) for x in range(416 // s)],
            dtype=np.float32,
        )

    def _candidates(self, frame, left, top):
        h, w = frame.shape[:2]
        r = 416 / max(h, w)
        image = np.full((416, 416, 3), 114, np.float32)
        image[: int(h * r), : int(w * r)] = cv2.resize(frame, (int(w * r), int(h * r)))
        pred = self.model.run(None, {"images": image.transpose(2, 0, 1)[None]})[0][0]
        score = pred[:, 4] * pred[:, 5]  # 물체일 점수 × COCO 사람 클래스 점수
        keep = score >= 0.30
        grid, raw = self.grid[keep], pred[keep]
        center = (raw[:, :2] + grid[:, :2]) * grid[:, 2:] / r
        span = np.exp(raw[:, 2:4]) * grid[:, 2:] / r
        for (x, y), (bw, bh), p in zip(center, span, score[keep]):
            if not (0 <= x < w and 0 <= y < h):
                continue
            yield (float(left + x - bw / 2), float(top + y - bh / 2), float(bw), float(bh)), float(p)

    def compare(self, bgr_image):
        """전체와 겹치는 네 영역에서 사람을 찾아 중복 사각형을 제거한다."""
        h, w = bgr_image.shape[:2]
        boxes = list(self._candidates(bgr_image, 0, 0))
        full = self._merge(boxes, w, h)
        cw, ch = round(w * 0.60), round(h * 0.65)
        for left in (0, w - cw):
            for top in (0, h - ch):
                crop = bgr_image[top : top + ch, left : left + cw]
                for box, score in self._candidates(crop, left, top):
                    x, y, bw, bh = box
                    if (left and x <= left + 2) or (top and y <= top + 2):
                        continue
                    if (not left and x + bw >= cw - 2) or (not top and y + bh >= ch - 2):
                        continue
                    boxes.append((box, score))
        return full, self._merge(boxes, w, h)

    @staticmethod
    def _merge(boxes, w, h):
        if not boxes:
            return []
        coords, scores = zip(*boxes)
        selected = cv2.dnn.NMSBoxes(coords, scores, 0.30, 0.45)
        return [
            (max(x, 0), max(y, 0), min(x + bw, w), min(y + bh, h))
            for i in np.asarray(selected).ravel()
            for x, y, bw, bh in [coords[i]]
        ]


def frames(path, seconds=35, hz=5):
    """프레임 번호는 1부터 시작한다. 영상은 원본 FPS를 이용해 중복 없이 추출한다."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError("사진을 읽을 수 없습니다.")
        yield 1, 0.0, image
        return
    if path.suffix.lower() not in {".mp4", ".mov", ".webm"}:
        raise ValueError("지원하는 파일은 JPG, PNG, MP4, MOV, WebM입니다.")
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not (0 < hz <= fps <= 240 and math.isfinite(seconds) and seconds > 0):
            raise ValueError("영상 형식이나 초당 프레임 수를 확인하세요.")
        sampled = 0
        for n in range(math.ceil(fps * seconds)):
            if not cap.grab():
                break
            if n != round(sampled * fps / hz):
                continue
            ok, frame = cap.retrieve()
            if not ok:
                raise ValueError("프레임을 읽지 못했습니다.")
            sampled += 1
            yield n + 1, round(n / fps, 4), frame
    finally:
        cap.release()


def measure(frame, detector):
    h, w = frame.shape[:2]
    if min(h, w) < 32 or max(h, w) > 12 * min(h, w):
        raise ValueError("사진 크기 또는 가로세로 비율을 확인하세요.")
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if gray.std() < 2:
        return None
    return detector.compare(frame)


def analyze(path, detector, preview=None):
    rows = []
    valid = 0
    for frame, t, img in frames(path):
        boxes = measure(img, detector)
        if boxes is not None:
            if valid == 0 and preview is not None:
                preview(img, boxes)
            valid += 1
        rows.append(
            {
                "frame": frame,
                "time_s": t,
                "full": len(boxes[0]) if boxes else None,
                "tiled": len(boxes[1]) if boxes else None,
            }
        )
    if not valid:
        raise ValueError("판독 가능한 화면이 없습니다. 영상 또는 노출 상태를 확인하세요.")
    return rows


def summarize(rows):
    valid = [r for r in rows if r["tiled"] is not None]
    return {
        "valid": len(valid),
        "unreadable": len(rows) - len(valid),
        "mean_full": mean(r["full"] for r in valid),
        "mean_tiled": mean(r["tiled"] for r in valid),
    }


def save(rows, path, mode="x"):
    with Path(path).open(mode, newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--csv", type=Path, help="프레임별 숫자를 새 파일로 저장")
    args = parser.parse_args()
    rows = analyze(args.media, Detector())
    print(json.dumps(summarize(rows), indent=2))
    if args.csv:
        save(rows, args.csv)
