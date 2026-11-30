import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');

// Minimal CSV parser (quotes, CRLF/LF/CR).
function parseCsv(s) {
  const rows = []; let row = [], f = '', q = false;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (q) {
      if (c === '"') { if (s[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else f += c;
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(f); f = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && s[i + 1] === '\n') i++;
      row.push(f); f = ''; rows.push(row); row = [];
    } else f += c;
  }
  if (f !== '' || row.length) { row.push(f); rows.push(row); }
  return rows;
}

const warn = (line, msg) => console.error(`warning: line ${line}: ${msg} (skipped)`);
const rows = parseCsv(text);
const header = (rows.shift() || []).map(h => h.trim().toLowerCase());
const col = n => header.indexOf(n);
const idx = Object.fromEntries(['employee', 'date', 'start', 'end', 'break_minutes'].map(n => [n, col(n)]));
for (const [n, i] of Object.entries(idx)) if (i < 0) { console.error(`missing column: ${n}`); process.exit(1); }

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(s);
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) return null;
  return h * 60 + mi;
}
function validDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return false;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3];
}

const days = new Map();   // key -> {name, date, minutes}
const seen = new Set();
rows.forEach((r, i) => {
  const line = i + 2;
  if (r.every(x => x.trim() === '')) return;
  const g = n => (r[idx[n]] ?? '').trim();
  const name = g('employee').replace(/\s+/g, ' ');
  const date = g('date');
  const start = parseTime(g('start')), end = parseTime(g('end'));
  const brk = g('break_minutes') === '' ? 0 : (/^\d+$/.test(g('break_minutes')) ? +g('break_minutes') : NaN);
  if (!name) return warn(line, 'missing employee');
  if (!validDate(date)) return warn(line, `bad date "${date}"`);
  if (start === null || end === null) return warn(line, 'bad start/end time');
  if (Number.isNaN(brk)) return warn(line, `bad break "${g('break_minutes')}"`);
  if (end < start) return warn(line, 'end before start');
  const paid = end - start - brk;
  if (paid < 0) return warn(line, 'break longer than shift');
  const key = `${name.toLowerCase()}|${date}`;
  const rowKey = `${key}|${start}|${end}|${brk}`;
  if (seen.has(rowKey)) return warn(line, 'duplicate row');
  seen.add(rowKey);
  const d = days.get(key) ?? { name, minutes: 0 };
  d.minutes += paid;
  days.set(key, d);
});

const totals = new Map(); // lowercased name -> {name, regular, overtime}
for (const [key, d] of days) {
  const k = key.split('|')[0];
  const t = totals.get(k) ?? { name: d.name, regular: 0, overtime: 0 };
  t.regular += Math.min(d.minutes, 480);
  t.overtime += Math.max(d.minutes - 480, 0);
  totals.set(k, t);
}
const out = {};
[...totals.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))
  .forEach(t => { out[t.name] = { regular: t.regular, overtime: t.overtime }; });
console.log(JSON.stringify(out));
