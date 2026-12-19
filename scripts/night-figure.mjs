// Shared drawing primitives for the two SafeNight research figures.
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { writeFile } from 'node:fs/promises';

const sharp = createRequire(new URL('../cloud/package.json', import.meta.url))('sharp');
export const mint = '#6ee7b7', white = '#f6f9fa', grey = '#b0bbc3', rule = '#263237';
export const violet = '#bfa6ff', amber = '#ffcb78', blue = '#86c8ff';
export const format = value => value.toLocaleString('en-US');
export const root = path => new URL('../' + path, import.meta.url);

function escape(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

export function figure(height, title, desc) {
  const body = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="${height}" viewBox="0 0 1200 ${height}" role="img" aria-labelledby="title desc" xml:lang="ko">`,
    `<title id="title">${escape(title)}</title><desc id="desc">${escape(desc)}</desc>`,
    '<defs><radialGradient id="aura"><stop stop-color="#0a3731" stop-opacity=".61"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>',
    `<rect width="1200" height="${height}" fill="#000"/>`,
    `<g font-family="'Apple SD Gothic Neo','Malgun Gothic','Noto Sans CJK KR','Noto Sans KR',sans-serif">`,
  ];
  const add = xml => body.push(xml);
  function text(x, y, value, size, fill = white, weight = 500, anchor = 'start', tracking = 0) {
    add(`<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}" letter-spacing="${tracking}">${escape(value)}</text>`);
  }
  function line(d, color = rule, width = 2, dash = '') {
    const style = dash ? ` stroke-dasharray="${dash}"` : '';
    add(`<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"${style}/>`);
  }
  function dot(x, y, r, fill, opacity = 1) {
    add(`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" opacity="${opacity}"/>`);
  }
  function brand(trailer) {
    // Shield geometry and the mint accent come from cloud/public/favicon.svg.
    add('<g transform="translate(47 34) scale(1.14)">');
    line('M24 8 37 13v10c0 8-5 13-13 17C16 36 11 31 11 23V13z', mint, 3);
    line('m18 23 4 4 8-9', mint, 3);
    add('</g>');
    text(105, 73, 'SafeNight', 35, white, 800, 'start', -0.8);
    text(1142, 70, trailer, 23, grey, 600, 'end');
  }
  async function save(name) {
    const svg = [...body, '</g></svg>', ''].join('\n');
    const stem = 'docs/assets/' + name;
    await writeFile(root(stem + '.svg'), svg);
    await sharp(Buffer.from(svg), { density: 216 }).png().toFile(fileURLToPath(root(stem + '.png')));
  }
  return { add, text, line, dot, brand, save };
}
