import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');

// Minimal CSV parser (quotes, CRLF/CR/LF).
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
  return rows.filter(r => r.some(x => x.trim() !== ''));
}

const rows = parseCsv(text);
const header = rows.shift().map(h => h.trim().toLowerCase());
const col = n => header.indexOf(n);
const idx = Object.fromEntries(['employee', 'date', 'start', 'end', 'break_minutes'].map(n => [n, col(n)]));
for (const [n, i] of Object.entries(idx)) if (i < 0) { console.error(`missing column: ${n}`); process.exit(1); }

const parseTime = s => {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(s);
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  return h > 24 || mi > 59 || (h === 24 && mi) ? null : h * 60 + mi;
};
const parseDate = s => {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]) return null;
  return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
};

const perDay = new Map(); // employee -> Map(date -> minutes)
let lineNo = 1;
for (const r of rows) {
  lineNo++;
  const get = n => (r[idx[n]] ?? '').trim();
  const emp = get('employee').replace(/\s+/g, ' ');
  const date = parseDate(get('date'));
  const s = parseTime(get('start')), e = parseTime(get('end'));
  const brRaw = get('break_minutes');
  const br = brRaw === '' ? 0 : (/^\d+(\.0+)?$/.test(brRaw) ? Math.round(+brRaw) : null);
  if (!emp || !date || s === null || e === null || br === null || e < s) {
    console.warn(`skipping row ${lineNo}: ${JSON.stringify(r)}`);
    continue;
  }
  const paid = Math.max(0, e - s - br);
  if (e - s - br < 0) console.warn(`row ${lineNo}: break exceeds shift, counted as 0`);
  if (!perDay.has(emp)) perDay.set(emp, new Map());
  const days = perDay.get(emp);
  days.set(date, (days.get(date) ?? 0) + paid);
}

const out = {};
for (const emp of [...perDay.keys()].sort()) {
  let regular = 0, overtime = 0;
  for (const m of perDay.get(emp).values()) {
    regular += Math.min(m, 480);
    overtime += Math.max(0, m - 480);
  }
  out[emp] = { regular, overtime };
}
console.log(JSON.stringify(out));
