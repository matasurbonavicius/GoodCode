import { readFileSync } from 'node:fs';

const warn = (m) => console.error(`warning: ${m}`);

function parseCsv(text) {
  const rows = [];
  let row = [], field = '', q = false, any = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else q = false; }
      else field += c;
    } else if (c === '"') { q = true; any = true; }
    else if (c === ',') { row.push(field); field = ''; any = true; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(field);
      if (any || row.length > 1 || row[0] !== '') rows.push(row);
      row = []; field = ''; any = false;
    } else { field += c; any = true; }
  }
  row.push(field);
  if (any || row.length > 1 || row[0] !== '') rows.push(row);
  return rows;
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(s);
  if (!m) return null;
  const h = +m[1], min = +m[2];
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

function validDate(s) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return `${m[1]}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }
let text;
try { text = readFileSync(file, 'utf8'); } catch (e) { console.error(`cannot read ${file}: ${e.message}`); process.exit(1); }
text = text.replace(/^﻿/, '');

const rows = parseCsv(text);
if (!rows.length) { console.log('{}'); process.exit(0); }
const header = rows[0].map((h) => h.trim().toLowerCase());
const col = {};
for (const k of ['employee', 'date', 'start', 'end', 'break_minutes']) {
  col[k] = header.indexOf(k);
  if (col[k] < 0) { console.error(`missing column: ${k}`); process.exit(1); }
}

const names = new Map();      // folded -> display name
const days = new Map();       // folded -> Map(date -> minutes)
const seen = new Set();

for (let i = 1; i < rows.length; i++) {
  const r = rows[i].map((x) => x.trim());
  const line = i + 1;
  if (r.every((x) => x === '')) continue;
  const name = (r[col.employee] || '').replace(/\s+/g, ' ');
  const date = validDate(r[col.date] || '');
  const s = parseTime(r[col.start] || '');
  const e = parseTime(r[col.end] || '');
  const bs = r[col.break_minutes] ?? '';
  const brk = bs === '' ? 0 : /^\d+(\.0+)?$/.test(bs) ? parseInt(bs, 10) : NaN;
  if (!name || !date || s === null || e === null || Number.isNaN(brk)) {
    warn(`line ${line}: unparseable row skipped: ${rows[i].join(',')}`); continue;
  }
  if (e <= s) { warn(`line ${line}: end not after start, skipped`); continue; }
  const key = name.toLowerCase();
  const sig = `${key}|${date}|${s}|${e}|${brk}`;
  if (seen.has(sig)) { warn(`line ${line}: exact duplicate shift skipped`); continue; }
  seen.add(sig);
  let paid = e - s - brk;
  if (paid < 0) { warn(`line ${line}: break longer than shift, counted as 0`); paid = 0; }
  if (!names.has(key)) { names.set(key, name); days.set(key, new Map()); }
  const d = days.get(key);
  d.set(date, (d.get(date) || 0) + paid);
}

const out = {};
const keys = [...names.keys()].sort((a, b) => (names.get(a) < names.get(b) ? -1 : names.get(a) > names.get(b) ? 1 : 0));
for (const k of keys) {
  let regular = 0, overtime = 0;
  for (const m of days.get(k).values()) { regular += Math.min(m, 480); overtime += Math.max(0, m - 480); }
  out[names.get(k)] = { regular, overtime };
}
console.log(JSON.stringify(out));
