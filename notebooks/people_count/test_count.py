"""원본 영상 없이도 결과표를 전부 검산한다. 설치한 영상 환경에서는 검출 규칙도 확인한다."""

import csv
import unittest
from importlib.util import find_spec
from pathlib import Path
from statistics import mean
from unittest.mock import Mock


class Results(unittest.TestCase):
    def test_all_samples(self):
        for scene, n, full, tiled, under in [("04", 175, 30.30, 17.65, 175), ("10", 109, 10.90, 5.85, 108)]:
            path = Path(__file__).parent / "examples" / f"MOT17-{scene}.csv"
            with path.open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), n)
            self.assertEqual(list(rows[0]), ["frame", "time_s", "full", "tiled", "reference"])
            self.assertEqual([int(r["frame"]) for r in rows], list(range(1, 6 * n + 1, 6)))
            self.assertEqual([float(r["time_s"]) for r in rows], [i / 5 for i in range(n)])
            for key, expected in [("full", full), ("tiled", tiled)]:
                mae = mean(abs(int(r[key]) - int(r["reference"])) for r in rows)
                self.assertEqual(round(mae, 2), expected)
            self.assertEqual(sum(int(r["tiled"]) < int(r["reference"]) for r in rows), under)
            self.assertTrue(all(int(r["reference"]) > 0 for r in rows))


@unittest.skipUnless(all(find_spec(k) for k in ("cv2", "numpy", "onnxruntime")), "영상 환경에서 실행")
class Counting(unittest.TestCase):
    def test_blank_and_zero_differ(self):
        import numpy as np

        from count import measure

        image = np.zeros((50, 80, 3), np.uint8)
        model = Mock()
        model.compare.return_value = ([], [])
        self.assertIsNone(measure(image, model))
        model.compare.assert_not_called()
        image[:20] = 100
        self.assertEqual(measure(image, model), ([], []))

    def test_duplicates(self):
        from count import Detector

        items = [((1, 1, 12, 14), 0.90), ((1, 2, 12, 14), 0.86), ((20, 20, 14, 10), 0.74)]
        self.assertEqual(len(Detector._merge(items, 40, 40)), 2)
        self.assertEqual(Detector._merge([], 32, 32), [])

    def test_blank_excluded(self):
        from count import summarize

        result = summarize([{"full": 2, "tiled": 4}, {"full": None, "tiled": None}, {"full": 0, "tiled": 0}])
        self.assertEqual(result, {"valid": 2, "unreadable": 1, "mean_full": 1, "mean_tiled": 2})

    def test_real_preview(self):
        from count import MODEL, Detector, frames, measure

        video = MODEL.parent / "MOT17-04-DPM-raw.webm"
        if not (video.is_file() and MODEL.is_file()):
            self.skipTest("공개 검증 자료가 준비된 경우에 실행")
        frame, t, image = next(frames(video))
        self.assertEqual((frame, t), (1, 0.0))
        self.assertEqual([len(a) for a in measure(image, Detector())], [16, 28])


if __name__ == "__main__":
    unittest.main()
