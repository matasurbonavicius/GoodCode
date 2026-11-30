import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');

// RFC-4180-ish CSV parser (quotes, CRLF/LF/CR)
function parseCsv(s) {
  const rows = []; let row = [], f = '', q = false, any = false;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (q) {
      if (c === '"') { if (s[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else f += c;
    } else if (c === '"') { q = true; any = true; }
    else if (c === ',') { row.push(f); f = ''; any = true; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && s[i + 1] === '\n') i++;
      row.push(f); if (any || f !== '') rows.push(row);
      row = []; f = ''; any = false;
    } else { f += c; any = true; }
  }
  row.push(f); if (any || f !== '') rows.push(row);
  return rows;
}

const rows = parseCsv(text);
if (!rows.length) { console.log('{}'); process.exit(0); }
const header = rows[0].map(h => h.trim().toLowerCase());
const col = n => header.indexOf(n);
const idx = Object.fromEntries(['employee', 'date', 'start', 'end', 'break_minutes'].map(n => [n, col(n)]));
for (const [n, i] of Object.entries(idx)) if (i < 0) { console.error(`missing column: ${n}`); process.exit(1); }

const warn = (n, m) => console.error(`line ${n}: skipped - ${m}`);
const toMin = t => {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(t);
  if (!m) return NaN;
  const h = +m[1], mi = +m[2];
  return h > 24 || mi > 59 || (h === 24 && mi) ? NaN : h * 60 + mi;
};

const days = new Map();   // key lower(name) -> {name, byDate: Map}
const seen = new Set();
rows.slice(1).forEach((r, k) => {
  const n = k + 2;
  const g = name => (r[idx[name]] ?? '').trim();
  const name = g('employee').replace(/\s+/g, ' ');
  const date = g('date'), s = toMin(g('start')), e = toMin(g('end'));
  const bs = g('break_minutes');
  const br = bs === '' ? 0 : Number(bs);
  if (r.every(x => x.trim() === '')) return;
  if (!name) return warn(n, 'no employee');
  const dm = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!dm || isNaN(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date) return warn(n, `bad date "${date}"`);
  if (isNaN(s) || isNaN(e)) return warn(n, 'bad start/end time');
  if (e < s) return warn(n, 'end before start');
  if (!Number.isInteger(br) || br < 0) return warn(n, `bad break "${bs}"`);
  const key = `${name.toLowerCase()}|${date}|${s}|${e}`;
  if (seen.has(key)) return warn(n, 'duplicate shift');
  seen.add(key);
  const paid = Math.max(0, e - s - br);
  if (e - s - br < 0) console.error(`line ${n}: warning - break longer than shift, counted as 0`);
  const nk = name.toLowerCase();
  if (!days.has(nk)) days.set(nk, { name, byDate: new Map() });
  const bd = days.get(nk).byDate;
  bd.set(date, (bd.get(date) ?? 0) + paid);
});

const out = {};
[...days.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0)).forEach(({ name, byDate }) => {
  let regular = 0, overtime = 0;
  for (const m of byDate.values()) { regular += Math.min(m, 480); overtime += Math.max(0, m - 480); }
  out[name] = { regular, overtime };
});
console.log(JSON.stringify(out));
