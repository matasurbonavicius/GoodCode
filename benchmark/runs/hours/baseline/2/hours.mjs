import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

const warn = (line, msg) => console.error(`warning: line ${line}: ${msg} (row skipped)`);

// RFC4180-ish parser: quotes, embedded commas, CRLF/CR/LF.
function parseCsv(text) {
  const rows = []; let row = [], f = '', q = false, startLine = 1, line = 1;
  const endRow = () => { row.push(f); f = ''; rows.push({ line: startLine, cells: row }); row = []; };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else { if (c === '\n') line++; f += c; }
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(f); f = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow(); line++; startLine = line;
    } else f += c;
  }
  if (f !== '' || row.length) endRow();
  return rows;
}

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');
const rows = parseCsv(text).filter(r => r.cells.some(c => c.trim() !== ''));
if (!rows.length) { console.log('{}'); process.exit(0); }

const header = rows[0].cells.map(h => h.trim().toLowerCase().replace(/[\s-]+/g, '_'));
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
function parseDate(s) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (d.getUTCFullYear() !== +m[1] || d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]) return null;
  return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
}

const names = new Map();           // key -> display name
const days = new Map();            // key -> Map(date -> minutes)
const seen = new Set();
const intervals = new Map();       // key|date -> [[s,e,line]]

for (const { line, cells } of rows.slice(1)) {
  const get = n => (cells[idx[n]] ?? '').trim();
  const name = get('employee').replace(/\s+/g, ' ');
  if (!name) { warn(line, 'missing employee'); continue; }
  const date = parseDate(get('date'));
  if (!date) { warn(line, `bad date "${get('date')}"`); continue; }
  const s = parseTime(get('start')), e = parseTime(get('end'));
  if (s === null || e === null) { warn(line, `bad time "${get('start')}"-"${get('end')}"`); continue; }
  if (e <= s) { warn(line, 'end is not after start'); continue; }
  const bs = get('break_minutes');
  let br = 0;
  if (bs !== '') {
    if (!/^\d+(\.0+)?$/.test(bs)) { warn(line, `bad break "${bs}"`); continue; }
    br = Math.floor(+bs);
  }
  const key = name.toLowerCase();
  const dupKey = `${key}|${date}|${s}|${e}|${br}`;
  if (seen.has(dupKey)) { warn(line, 'exact duplicate of an earlier row'); continue; }
  seen.add(dupKey);

  const dk = `${key}|${date}`;
  const list = intervals.get(dk) ?? [];
  if (list.some(([a, b]) => s < b && a < e)) console.error(`warning: line ${line}: overlaps another shift for ${name} on ${date} (counted anyway)`);
  list.push([s, e]); intervals.set(dk, list);

  let paid = e - s - br;
  if (paid < 0) { console.error(`warning: line ${line}: break exceeds shift length, paid time set to 0`); paid = 0; }
  if (!names.has(key)) { names.set(key, name); days.set(key, new Map()); }
  const dm = days.get(key);
  dm.set(date, (dm.get(date) ?? 0) + paid);
}

const out = {};
for (const key of [...names.keys()].sort((a, b) => (names.get(a) < names.get(b) ? -1 : names.get(a) > names.get(b) ? 1 : 0))) {
  let regular = 0, overtime = 0;
  for (const m of days.get(key).values()) { regular += Math.min(m, 480); overtime += Math.max(m - 480, 0); }
  out[names.get(key)] = { regular, overtime };
}
console.log(JSON.stringify(out));
