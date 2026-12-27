"""개인 컴퓨터에서만 열리는 사람 수 인식 데모."""

import os

os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "25000000")
import argparse
import csv
import webbrowser
from base64 import b64encode
from email import policy
from email.parser import BytesParser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import cv2

from count import MODEL, ROOT, Detector, analyze, frames, measure, summarize

LOCK = Lock()
CSS = (ROOT / "style.css").read_text()
OPENING = """<h1>야간 영상에 몇 명이 보일까?</h1>
<p>같은 모델로 전체 화면을 한 번 본 결과와 네 곳을 확대해 함께 본 결과를 비교합니다.</p>
<form method="post" action="/" enctype="multipart/form-data">
<input aria-label="사진 또는 영상" type="file" name="media" required accept=".jpg,.jpeg,.png,.mp4,.mov,.webm">
<button>사람 수 세기</button></form>
<small>사용 권한이 있는 파일만 선택하세요. 이 컴퓨터에서 처리하며 32MB 이하, 영상은 처음 35초까지 초당 5장씩 확인합니다.</small>
<nav><a href="/04">고정 카메라 예시</a><a href="/10">이동 카메라 예시</a></nav>"""


def preview(image, boxes):
    views = []
    for label, items, color in zip(("전체 화면", "확대 영역 추가"), boxes, ((64, 183, 254), (174, 237, 34))):
        img = image.copy()
        for x1, y1, x2, y2 in items:
            cv2.rectangle(
                img, (round(x1), round(y1)), (round(x2), round(y2)), color, max(1, img.shape[1] // 640)
            )
        encoded = b64encode(cv2.imencode(".jpg", img)[1]).decode()
        views.append(
            f'<figure><img alt="{label} 검출 상자" src="data:image/jpeg;base64,{encoded}"><figcaption>{label} · {len(items)}명</figcaption></figure>'
        )
    return "<section>" + "".join(views) + "</section>"


def stats(rows):
    s = summarize(rows)
    items = [
        ("판독 화면", str(s["valid"]) + "장"),
        ("판독 보류", str(s["unreadable"]) + "장"),
        ("전체 화면 평균", f"{s['mean_full']:.2f}명"),
        ("확대 추가 평균", f"{s['mean_tiled']:.2f}명"),
    ]
    return (
        '<div class="stats">'
        + "".join(f"<div>{label}<b>{text}</b></div>" for label, text in items)
        + "</div>"
    )


@lru_cache(maxsize=2)
def sample(scene):
    path = MODEL.parent / f"MOT17-{scene}-DPM-raw.webm"
    with (ROOT / "examples" / f"MOT17-{scene}.csv").open() as source:
        rows = [{k: int(row[k]) for k in ("full", "tiled", "reference")} for row in csv.DictReader(source)]
    text = f"<h2>MOT17-{scene} · 첫 화면의 주석 {rows[0]['reference']}명</h2>"
    if path.is_file() and MODEL.is_file():
        image = next(frames(path))[2]
        text += preview(image, measure(image, Detector()))
    else:
        text += (
            "<p>저장된 집계표를 표시합니다. 첫 화면을 보려면 python verify.py --evaluate 를 실행하세요.</p>"
        )
    text += "<h2>영상 전체의 저장된 실험 결과</h2>" + stats(rows)
    errors = [sum(abs(r[k] - r["reference"]) for r in rows) / len(rows) for k in ("full", "tiled")]
    return (
        text
        + f"<p>화면당 평균 절대 오차는 {errors[0]:.2f}명에서 {errors[1]:.2f}명으로 줄었습니다. 확대 후에도 {len(rows)}장 중 {sum(r['tiled'] < r['reference'] for r in rows)}장에서 주석보다 적게 셌습니다.</p>"
    )


def process(handler):
    n = int(handler.headers.get("Content-Length", "0"))
    if not 0 < n < 33 * 1024**2 or handler.headers.get_content_type() != "multipart/form-data":
        raise ValueError
    header = handler.headers["Content-Type"]
    msg = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {header}\r\n\r\n".encode() + handler.rfile.read(n)
    )
    part = next(
        (p for p in msg.iter_parts() if p.get_param("name", header="content-disposition") == "media"), None
    )
    raw = part.get_payload(decode=True) if part else None
    if not raw or len(raw) > 32 * 1024**2:
        raise ValueError
    if raw.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = ".png"
    elif raw[4:8] == b"ftyp":
        ext = ".mp4"
    elif raw.startswith(b"\x1a\x45\xdf\xa3"):
        ext = ".webm"
    else:
        raise ValueError
    first = []
    with TemporaryDirectory() as folder:
        path = Path(folder) / ("input" + ext)
        path.write_bytes(raw)
        rows = analyze(path, Detector(), lambda image, boxes: first.append(preview(image, boxes)))
    return (
        "<h2>처음 판독한 화면</h2>"
        + first[0]
        + stats(rows)
        + "<p>임시 파일을 삭제했습니다. 검출이 없더라도 실제로 비어 있었다고 단정할 수 없습니다.</p>"
    )


class Local(BaseHTTPRequestHandler):
    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin") not in (None, "http://" + host):
            return self.send_error(403)
        if self.path not in ("/", "/04", "/10") or (self.command == "POST" and self.path != "/"):
            return self.send_error(404)
        code = 200
        with LOCK:
            try:
                body = process(self) if self.command == "POST" else sample(self.path[1:] or "04")
            except (OSError, ValueError, cv2.error):
                body = "<p>분석할 수 없습니다. 파일 형식과 화면 상태, 모델 준비 여부를 확인하세요.</p>"
                code = 400
        data = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SafeNight | 사람 수 인식</title><style>{CSS}</style><main><header>Safe<span>Night</span>　 /　 사람 수 인식</header>
{OPENING}{body}<footer>같은 사람이 여러 화면에 나타날 수 있습니다. 이 결과는 통행량이나 안전 점수로 환산하지 않습니다.<br>
표본과 주석 출처　<a href="https://motchallenge.net/data/MOT17/">MOTChallenge MOT17</a> · 검출 상자와 집계 추가 · <a href="https://creativecommons.org/licenses/by-nc-sa/3.0/">CC BY-NC-SA 3.0</a></footer></main></html>""".encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


def run(port, show):
    with ThreadingHTTPServer(("127.0.0.1", port), Local) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if show:
            webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8732)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    run(args.port, args.open)
