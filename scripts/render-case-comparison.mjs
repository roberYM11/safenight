// Run from the repository root with Node 26 after installing cloud dependencies.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { loadBundle, predict } from '../cloud/app/server/forest.ts';

import { figure, root as fromRoot, grey, white, mint, violet, format } from './night-figure.mjs';
const read = path => readFile(fromRoot(path), 'utf8');
const model = await loadBundle(
  await read('cloud/app/server/data/model.json'),
  await read('cloud/app/server/data/manifest.json'),
);

// The corrected numerical snapshot has no quoted fields.
const snapshot = await read('notebooks/data/score_research.csv');
assert.ok(!snapshot.includes('"'), 'Expected the unquoted research snapshot');
const [header, ...lines] = snapshot.trimEnd().split(/\r?\n/).map(line => line.split(','));
const when = '2025-10-12_00:07:00';
const cases = ['V02Q1940195', 'V02Q1940220'].map(id => {
  const matches = lines.filter(line =>
    line[header.indexOf('sensor_id')] === id && line[header.indexOf('time')] === when);
  assert.equal(matches.length, 1, `Expected exactly one observation for ${id}`);
  const value = name => {
    const raw = matches[0][header.indexOf(name)];
    assert.ok(raw && Number.isFinite(Number(raw)), `Missing ${name} for ${id}`);
    return Number(raw);
  };
  const lux = value('조도 평균(lux)');
  const noise = value('소음 평균(dB)');
  return {
    id, lux, noise, cctv: value('CCTV_개수_25m'), rule: value('safety_index'),
    prediction: predict(model, lux, noise),
  };
});
const [a, b] = cases;
assert.deepEqual([a.lux, a.noise, a.cctv, b.lux, b.noise, b.cctv], [2, 42, 4, 2, 42, 0]);
assert.equal(a.prediction, b.prediction);
assert.equal(a.rule - b.rule, 25);
const fixed = n => n.toFixed(2);
const timestamp = when.slice(0, 16).replace('_', ' ').replaceAll('-', '.') + ' KST';
// Project actual station positions onto a local plane, north up. One point per site.
const sites = new Map();
for (const row of lines) {
  const lon = Number(row[header.indexOf('경도')]);
  const lat = Number(row[header.indexOf('위도')]);
  assert.ok(Number.isFinite(lon) && Number.isFinite(lat));
  const id = row[header.indexOf('sensor_id')];
  if (sites.has(id)) assert.deepEqual(sites.get(id), [lon, lat]);
  sites.set(id, [lon, lat]);
}
const status = JSON.parse(await read('docs/evidence/perception-status.json'));
assert.equal(sites.size, status.sites);
assert.equal(lines.length, status.observations);
const coordinates = [...sites.values()];
const limits = axis => [Math.min(...coordinates.map(p => p[axis])), Math.max(...coordinates.map(p => p[axis]))];
const [west, east] = limits(0), [south, north] = limits(1);
const aspect = Math.cos((north + south) * Math.PI / 360);
const scale = Math.min(510 / ((east - west) * aspect), 330 / (north - south));
const project = ([lon, lat]) => [
  Math.round(882 + (lon - (west + east) / 2) * scale * aspect),
  Math.round(267 - (lat - (south + north) / 2) * scale),
];
const { add, text, line, dot, brand, save } = figure(768, '두 센서가 같은 조도와 소음을 기록한 밤',
  `${timestamp}. 서울 센서 ${sites.size}곳 중 두 곳의 평균 조도는 ${a.lux} lux, 소음은 ${a.noise} dB다. 각각 반경 25m 안의 CCTV 기록이 ${a.cctv}건과 ${b.cctv}건이라 산식은 ${fixed(a.rule)}점과 ${fixed(b.rule)}점을 낸다. 지도 모델은 둘 다 ${fixed(a.prediction)}점으로 추정한다.`);

add('<ellipse cx="882" cy="260" rx="410" ry="320" fill="url(#aura)"/>');
brand('서울  S-DoT     /     ' + timestamp);
text(60, 175, '같은 밝기와 소음,', 64, white, 800, 'start', -2.2);
text(60, 252, '환경점수는 25점 차이', 58, mint, 800, 'start', -2.2);
text(62, 331, '평균 조도', 25, grey, 600);
text(302, 331, '평균 소음', 25, grey, 600);
text(60, 398, a.lux, 66, white, 700);
text(111, 397, 'lux', 34, grey, 500);
text(300, 398, a.noise, 66, white, 700);
text(390, 397, 'dB', 34, grey, 500);
line('M246 311v87', '#33433f');
for (const coord of coordinates) {
  const [x, y] = project(coord);
  dot(x, y, 2.6, mint, .76);
}
for (const [index, sensor] of cases.entries()) {
  const [x, y] = project(sites.get(sensor.id));
  const sign = index ? -1 : 1;
  const labelX = index ? 633 : 1120;
  const labelY = index ? y - 15 : y - 48;
  dot(x, y, 20, mint, .15);
  dot(x, y, 11, '#000');
  dot(x, y, 6, white);
  line(`M${x + sign * 9} ${y}l${sign * 18} ${labelY - y}H${labelX - sign * 19}`, white, 1.8);
  dot(labelX, labelY, 20, white);
  text(labelX, labelY + 9, index + 1, 25, '#000', 800, 'middle');
}
text(1141, 445, '서울 센서 ' + format(sites.size) + '곳', 21, grey, 500, 'end');
line('M60 478H1140');
text(60, 532, '반경 25m 안의 CCTV 기록', 25, grey, 600);
const scoreX = value => Math.round(422 + (value - 60) * 17.4);
const shared = scoreX(a.prediction);
const diamond = (x, y) => add(`<path d="M${x} ${y-11}l11 11-11 11-11-11z" fill="${violet}"/>`);
dot(440, 523, 8, mint);
text(462, 532, '환경점수 산식', 25, mint, 700);
diamond(shared - 107, 523);
text(shared - 86, 532, '지도 모델 ' + fixed(a.prediction) + '점', 25, violet, 700);
for (const tick of [60, 70, 80, 90, 100]) {
  const x = scoreX(tick);
  line(`M${x} 561V689`, '#24302f', 1.5);
  text(x, 728, tick === 100 ? '100점' : tick, 22, grey, 500, 'middle');
}
line(`M${shared} 548V687`, violet, 1.8, '5 7');
for (const [i, sensor] of cases.entries()) {
  const y = 587 + 80 * i;
  const x = scoreX(sensor.rule);
  dot(80, y, 20, white);
  text(80, y + 9, i + 1, 25, '#000', 800, 'middle');
  text(120, y + 10, sensor.cctv + '건', 32, white, 700);
  text(191, y + 8, sensor.id, 22, grey);
  line(`M${x} ${y}H${shared}`, '#526462', 5);
  diamond(shared, y);
  dot(x, y, 10, mint);
  text(x + (i ? -18 : 18), y + 11, fixed(sensor.rule), 31, mint, 800, i ? 'end' : 'start');
}
await save('same-inputs');
