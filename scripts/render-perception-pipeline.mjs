// Run from the repository root with Node 26 and the cloud dependencies installed.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { figure, root, format, mint, grey, white, amber, blue, violet, rule } from './night-figure.mjs';

const json = async path => JSON.parse(await readFile(root(path), 'utf8'));
const data = await json('docs/evidence/perception-status.json');
const source = await json('notebooks/data/score_research.provenance.json');
assert.equal(source.output_sha256, data.observations_sha256);
assert.equal(source.rows_out, data.observations);
assert.equal(source.sensors, data.sites);
assert.equal(source.rows_in - source.missing_illumination - source.invalid_coordinates
  - source.repeated_sensor_time_removed, data.observations);
assert.equal(data.features.length, 12);
// This illustration explicitly describes a study without ratings. Update it when results are available.
assert.equal(data.status, 'labels_unavailable');
assert.equal(data.ratings, 0);
assert.equal(data.metrics, null);

const { add, text, line, dot, brand, save } = figure(1752, 'SafeNight 체감 안전도 추정 과정',
  `서울 센서 ${format(data.sites)}곳에서 얻은 관측 ${format(data.observations)}건을 정리했다. 설문 응답이 없어 학습은 보류한다. 응답이 모이면 같은 장소의 모든 시간대를 함께 분리한 뒤 기존 산식, 직접 예측, 잔차 보정을 비교한다. 맨 아래는 가상의 한 장면을 이용한 계산 예시다.`);

function step(y, num, title, filled) {
  dot(75, y, 25, filled ? mint : '#000');
  if (!filled) add(`<circle cx="75" cy="${y}" r="24" stroke="${mint}" stroke-width="2.4" fill="none"/>`);
  text(75, y + 9, num, 25, filled ? '#06140f' : mint, 800, 'middle');
  text(130, y + 13, title, 39, white, 800, 'start', -1);
}
function arrow(x1, y, x2, color) {
  line(`M${x1} ${y}H${x2}m-11 -9l11 9-11 9`, color, 2.8);
}
brand('서울 야간 보행 연구     /     ' + source.date.replaceAll('-', '.'));
text(58, 163, '센서 기록에서 체감점수까지', 61, white, 800, 'start', -1.9);
line('M60 202H1140');
line('M75 264V606', '#388d74', 3);
line('M75 606V1322', '#417463', 3, '5 10');

step(264, '1', '야간 관측을 정리해 입력 변수 12개를 만든다', true);
text(130, 342, format(source.rows_in) + '건', 48, white, 700);
arrow(338, 325, 425, mint);
text(465, 342, format(data.observations) + '건', 48, mint, 800);
text(663, 340, '·', 42, grey);
text(705, 342, '센서 ' + format(data.sites) + '곳', 43, white, 700);
text(130, 394, `조도 누락 ${source.missing_illumination}건, 좌표 오류 ${source.invalid_coordinates}건, 중복 관측 ${source.repeated_sensor_time_removed}건을 제외했다.`, 26, grey);

// One short segment per feature, grouped by source.
const groups = [
  [3, '조도 3개', '최소·평균·최대', mint],
  [4, '소음 4개', '최소·평균·최대·변동', blue],
  [3, '주변 시설 3개', '반경 25m 기록 수', violet],
  [2, '시각 2개', '사인·코사인', amber],
];
let start = 130;
for (const [count, title, subtitle, color] of groups) {
  for (let j = 0; j < count; j++) {
    add(`<rect x="${start + j * 83}" y="436" width="76" height="10" rx="2" fill="${color}"/>`);
  }
  text(start, 489, title, 28, color, 700);
  text(start, 526, subtitle, 24, grey);
  start += count * 83 + 7;
}

step(606, '2', '같은 장소와 시각의 설문을 관측에 연결한다', false);
text(130, 687, 'S', 46, mint, 800);
text(182, 684, '환경점수', 32, white, 700);
text(130, 728, '센서와 시설 기록에 기존 산식 적용', 25, grey);
text(688, 687, 'Y', 46, violet, 800);
text(740, 684, '체감점수', 32, white, 700);
text(688, 728, '같은 장면을 평가한 응답의 평균', 25, grey);
line('M140 757v19q0 25 25 25H455m-12 -10 12 10-12 10', mint, 2.5);
line('M1122 757v19q0 25-25 25H808m12 -10-12 10 12 10', violet, 2.5);
text(632, 815, '잔차  =  Y − S', 44, white, 700, 'middle');
line('M130 866H1136', '#725435', 1.8, '5 9');
dot(144, 907, 13, amber, .15);
dot(144, 907, 6, amber);
text(169, 916, `현재 응답 ${data.ratings}건`, 27, amber, 800);
text(391, 916, '두 곳 이상에서 응답이 모이면 학습과 평가를 시작한다.', 25, grey);

step(999, '3', '처음 보는 장소에서 세 가지 방법을 비교한다', false);
text(130, 1063, '좌표를 최대 다섯 묶음으로 나눈다. 평가할 좌표의 모든 시간대를 학습에서 제외한다.', 26, grey);
const paths = [
  ['A', '기존 산식', '기존 가중치 유지', '환경점수 S', mint],
  ['B', '직접 예측', '랜덤 포레스트로 Y 학습', '예측한 체감점수', blue],
  ['C', '잔차 보정', '랜덤 포레스트로 Y − S 학습', 'S + 예측 잔차', violet],
];
for (const [index, [key, title, method, output, color]] of paths.entries()) {
  const y = 1124 + index * 60;
  text(130, y, key, 28, color, 800);
  text(180, y, title, 28, white, 700);
  text(367, y, method, 26, grey);
  arrow(738, y - 10, 797, color);
  text(835, y, output, 29, color, 700);
  if (key === 'C') text(1139, y, '0~100점', 23, grey, 500, 'end');
}
step(1322, '4', '예측을 마친 뒤 설문 평균과의 오차를 구한다', false);
text(130, 1384, '지점마다 같은 비중으로 MAE와 RMSE를 계산한다. 평균 잔차만 더한 값과도 비교한다.', 25, grey);
line('M60 1430H1140');
text(60, 1490, '잔차 보정 예시', 34, white, 800);
text(1140, 1489, '가상 장면  ·  실제 성능은 미측정', 25, amber, 700, 'end');
text(60, 1545, '산식 82점에 예측 잔차 −8점을 더하면 74점이다. 설문 평균을 72점으로 가정했다.', 26, grey);

// All values below refer to one hypothetical held-out scene.
const x = value => 106 + (value - 72) * 94;
const baseline = 1625;
line(`M${x(72)} ${baseline}H${x(82)}`, '#53615f', 4);
for (let value = 72; value <= 82; value++) {
  line(`M${x(value)} ${baseline - 6}v12`, '#83938e', 2);
}
line(`M${x(82) - 20} 1603H${x(74) + 20}m11 -9-11 9 11 9`, violet, 3);
text(671, 1590, '−8점', 27, violet, 700, 'middle');
for (const [score, name, color] of [[72, '설문 평균', white], [74, '보정 후', violet], [82, '기존 산식', mint]]) {
  dot(x(score), baseline, 15, '#000');
  dot(x(score), baseline, 10, color);
  text(x(score), 1676, name, 24, grey, 600, 'middle');
  text(x(score), 1719, score + '점', 34, color, 800, 'middle');
}
text(671, 1691, '절대오차  10점 → 2점', 30, white, 700, 'middle');
await save('perception-pipeline');
