import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

const warn = (n, msg) => console.error(`warning: line ${n}: ${msg}`);

// Minimal CSV parser (quotes, escaped quotes, CRLF/LF/CR).
function parseCsv(text) {
  const rows = []; let row = [], f = '', q = false, line = 1, start = 1;
  const endRow = () => { row.push(f); rows.push({ line: start, cells: row }); row = []; f = ''; };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else { if (c === '\n') line++; f += c; }
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(f); f = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow(); line++; start = line;
    } else f += c;
  }
  if (f !== '' || row.length) endRow();
  return rows;
}

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');
const rows = parseCsv(text).filter(r => r.cells.some(c => c.trim() !== ''));
if (!rows.length) { console.log('{}'); process.exit(0); }

const norm = s => s.trim().toLowerCase().replace(/[\s-]+/g, '_');
const header = rows[0].cells.map(norm);
const col = n => header.indexOf(n);
const ix = { e: col('employee'), d: col('date'), s: col('start'), n: col('end'), b: col('break_minutes') };
if (ix.e < 0 || ix.d < 0 || ix.s < 0 || ix.n < 0) {
  console.error('error: header must contain employee,date,start,end,break_minutes'); process.exit(1);
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(s.trim());
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) return null;
  return h * 60 + mi;
}
function parseDate(s) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s.trim());
  if (!m) return null;
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return `${m[1]}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

const people = new Map(); // key -> { name, days: Map(date -> {paid, spans[]}) }
const seen = new Set();

for (const { line, cells } of rows.slice(1)) {
  const get = i => (i >= 0 && cells[i] !== undefined ? cells[i] : '');
  const name = get(ix.e).trim().replace(/\s+/g, ' ');
  const date = parseDate(get(ix.d));
  const st = parseTime(get(ix.s));
  const en = parseTime(get(ix.n));
  const rawBreak = get(ix.b).trim();
  const brk = rawBreak === '' ? 0 : /^\d+(\.0+)?$/.test(rawBreak) ? Math.floor(+rawBreak) : NaN;

  if (!name) { warn(line, 'missing employee, skipped'); continue; }
  if (!date) { warn(line, `bad date "${get(ix.d)}", skipped`); continue; }
  if (st === null || en === null) { warn(line, 'bad start/end time, skipped'); continue; }
  if (Number.isNaN(brk)) { warn(line, `bad break "${rawBreak}", skipped`); continue; }
  if (en <= st) { warn(line, 'end not after start, skipped'); continue; }

  const key = name.toLowerCase();
  const dedupe = `${key}|${date}|${st}|${en}|${brk}`;
  if (seen.has(dedupe)) { warn(line, 'duplicate of an earlier row, skipped'); continue; }
  seen.add(dedupe);

  let p = people.get(key);
  if (!p) people.set(key, p = { name, days: new Map() });
  let day = p.days.get(date);
  if (!day) p.days.set(date, day = { paid: 0, spans: [] });
  if (day.spans.some(([a, b]) => st < b && en > a)) warn(line, `overlaps another shift for ${name} on ${date}`);
  day.spans.push([st, en]);

  let paid = en - st - brk;
  if (paid < 0) { warn(line, 'break longer than shift, counted as 0'); paid = 0; }
  day.paid += paid;
}

const out = {};
const sorted = [...people.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
for (const p of sorted) {
  let regular = 0, overtime = 0;
  for (const { paid } of p.days.values()) {
    regular += Math.min(paid, 480);
    overtime += Math.max(paid - 480, 0);
  }
  out[p.name] = { regular, overtime };
}
console.log(JSON.stringify(out));
