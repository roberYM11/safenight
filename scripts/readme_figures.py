"""Rebuild the README figures with Python's standard library, from any directory."""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = (2, 42)  # Mean illuminance (lx), mean noise (dB).
PAIR = {
    142915,
    142922,
}  # Source rows at 00:07, differing only in CCTV among rule inputs.


def map_score():
    """Follow the same branches as cloud/app/server/forest.ts for this integer pair."""
    path = ROOT / "cloud/app/server/data/model.json"
    model = json.loads(path.read_text(encoding="utf-8"))
    if model["features"] != ["lux", "noise_db"]:
        raise ValueError("Map model inputs have changed. Revisit this comparison.")
    total = 0.0
    for tree in model["trees"]:
        node = tree[0]
        while node["left"] != -1:
            value = INPUTS[node["feature"]]
            node = tree[node["left"] if value <= node["threshold"] else node["right"]]
        total += node["value"]
    return total / len(model["trees"])


def observations():
    path = ROOT / "notebooks/data/score_research.csv"
    groups = defaultdict(list)
    sites = set()
    locations = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            locations[row["sensor_id"]] = (float(row["경도"]), float(row["위도"]))
            if (float(row["조도 평균(lux)"]), float(row["소음 평균(dB)"])) != INPUTS:
                continue
            sites.add(row["sensor_id"])
            groups[int(row["CCTV_개수_25m"])].append(
                (float(row["safety_index"]), int(row["raw_index"]))
            )
    ids = {index for group in groups.values() for _, index in group}
    if (
        len(locations) != 652
        or len(sites) != 7
        or len(ids) != 12
        or not PAIR <= ids
        or set(groups) != {0, 1, 3, 4, 5}
    ):
        raise ValueError("The example no longer matches the source observations.")
    return groups, sites, locations


def y(score):
    return 56 + (100 - score) * 5.8


def render(groups, prediction):
    svg = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="740" height="374" viewBox="0 0 740 374"'
            ' role="img" aria-labelledby="title desc">'
        ),
        '<title id="title">평균 조도 2 lx, 평균 소음 42 dB인 일곱 곳의 관측 12건</title>',
        (
            f'<desc id="desc">점은 시설을 반영한 환경점수, 점선은 지도 모형의 추정값 {prediction:.2f}점이다. '
            "검은 점은 0시 7분에 소음 범위와 조명 기록까지 같았던 두 지점이다. CCTV 기록이 2건인 관측은 없다.</desc>"
        ),
        '<rect width="100%" height="100%" fill="white"/>',
        (
            '<g font-family="Arial, Apple SD Gothic Neo, Malgun Gothic, Noto Sans CJK KR, sans-serif"'
            ' font-size="21" fill="black" text-anchor="middle">'
        ),
        '<text x="10" y="29" text-anchor="start" font-weight="600">환경점수(점)</text>',
        '<path d="M65 50V288H720" stroke="black" stroke-width="1.7" fill="none"/>',
    ]
    for tick in range(60, 101, 10):
        svg.append(f'<path d="M58 {y(tick)}h7" stroke="black" stroke-width="1.5"/>')
        svg.append(f'<text x="48" y="{y(tick) + 7}" text-anchor="end">{tick}</text>')
    svg.append(
        f'<path d="M66 {y(prediction):.2f}H720" stroke="black" stroke-width="2.4"'
        ' stroke-dasharray="10 7"/>'
    )
    svg.append(
        f'<text x="87" y="{y(prediction) - 15:.2f}" text-anchor="start" font-weight="600">'
        f"지도 모형의 추정값 {prediction:.2f}점</text>"
    )

    highest = max(point for group in groups.values() for point in group)
    for count in range(6):
        x = 117 + count * 110
        svg.append(f'<path d="M{x} 288v7" stroke="black" stroke-width="1.5"/>')
        svg.append(f'<text x="{x}" y="322">{count}건</text>')
        group = sorted(groups.get(count, []))
        # Separate overlapping observations horizontally within the same category.
        others = [point for point in group if point[1] not in PAIR]
        for score, index in group:
            focus = index in PAIR
            shift = (
                0
                if focus
                else 19 * (others.index((score, index)) - (len(others) - 1) / 2)
            )
            cx, cy = x + shift, y(score)
            ink = "black" if focus else "white"
            svg.append(
                f'<circle cx="{cx:g}" cy="{cy:.2f}" r="6.8" fill="{ink}" '
                f'stroke="black" stroke-width="2.4"><title>CCTV {count}건, {score:.2f}점</title></circle>'
            )
            if focus:
                offset, align = (17, "start") if count == 0 else (-17, "end")
                svg.append(
                    f'<text x="{cx + offset}" y="{cy + 7:.2f}" text-anchor="{align}" '
                    f'font-weight="700">{score:.2f}</text>'
                )
            elif (score, index) == highest:
                svg.append(f'<text x="{cx:g}" y="{cy - 17:.2f}">{score:.2f}</text>')
    svg.append(
        '<text x="393" y="362" font-size="22" font-weight="600">센서 반경 25 m 안의 CCTV 설치 기록 수</text>'
    )
    svg.append("</g>\n</svg>\n")
    return "\n".join(svg)


def masthead(locations, selected):
    """Project the sensor coordinates north-up. Rings mark the sites in the comparison."""
    lon, lat = zip(*locations.values())
    w, e, s, n = min(lon), max(lon), min(lat), max(lat)
    aspect = math.cos(math.radians((s + n) / 2))
    scale = min(420 / ((e - w) * aspect), 265 / (n - s))
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="300" viewBox="0 0 1040 300" role="img" aria-labelledby="name desc">',
        '<title id="name">SafeNight</title>',
        '<desc id="desc">2025년 10월 12일 분석에 쓴 서울 센서 652곳의 실제 위치. 큰 원은 평균 조도 2 lx, 평균 소음 42 dB가 관측된 7곳이다.</desc>',
        "<style>svg{color:#151515}.paper{fill:white}@media(prefers-color-scheme:dark){svg{color:#f0f3f6}.paper{fill:#0d1117}}</style>",
        '<g fill="currentColor" font-family="Arial, Apple SD Gothic Neo, Malgun Gothic, sans-serif">',
        '<text x="10" y="155" font-size="106" font-weight="700" letter-spacing="-5">SafeNight</text>',
        '<text x="17" y="212" font-size="32" font-weight="500">서울의 밤을 기록한 센서 652곳</text>',
    ]
    for key in sorted(locations, key=lambda k: (k in selected, k)):
        lon_i, lat_i = locations[key]
        x = 811 + (lon_i - (e + w) / 2) * scale * aspect
        y = 150 - (lat_i - (s + n) / 2) * scale
        center = f'cx="{x:.1f}" cy="{y:.1f}"'
        if key in selected:
            items.append(
                f'<circle {center} r="7.9" class="paper" stroke="currentColor" stroke-width="2.4"/>'
            )
        items.append(f'<circle {center} r="2.65"/>')
    return "\n".join([*items, "</g>", "</svg>", ""])


if __name__ == "__main__":
    folder = ROOT / "docs/assets"
    points, selected, positions = observations()
    score = map_score()
    (folder / "score-observations.svg").write_text(
        render(points, score), encoding="utf-8"
    )
    (folder / "seoul.svg").write_text(masthead(positions, selected), encoding="utf-8")
    values = [v for group in points.values() for v, _ in group]
    print(
        f"서울 센서 {len(positions)}곳 중 평균 조도 2 lx, 소음 42 dB인 {len(selected)}곳, 관측 {len(values)}건"
    )
    print(f"환경점수 {min(values):.2f}~{max(values):.2f}점 / 지도 모형 {score:.2f}점")
