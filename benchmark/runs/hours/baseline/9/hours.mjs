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
      row.push(f); rows.push(row); row = []; f = '';
    } else f += c;
  }
  if (f !== '' || row.length) { row.push(f); rows.push(row); }
  return rows;
}

const warn = (line, msg) => console.error(`warning: line ${line}: ${msg} (row skipped)`);
const toMin = t => {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(t);
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  return h > 24 || mi > 59 || (h === 24 && mi > 0) ? null : h * 60 + mi;
};
const validDate = d => {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d);
  if (!m) return false;
  const dt = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return dt.getUTCFullYear() === +m[1] && dt.getUTCMonth() === +m[2] - 1 && dt.getUTCDate() === +m[3];
};

const rows = parseCsv(text);
const days = new Map(); // employee -> Map(date -> paid minutes)
const seen = new Set();
let header = true;

rows.forEach((r, idx) => {
  const line = idx + 1;
  const cells = r.map(c => c.trim());
  if (cells.every(c => c === '')) return;
  if (header) {
    header = false;
    if (cells[0].toLowerCase() === 'employee') return;
  }
  if (cells.length < 5) return warn(line, 'expected 5 columns');
  const name = cells[0].replace(/\s+/g, ' ');
  const [, date, st, en, br] = cells;
  if (!name) return warn(line, 'missing employee');
  if (!validDate(date)) return warn(line, `bad date "${date}"`);
  const s = toMin(st), e = toMin(en);
  if (s === null) return warn(line, `bad start "${st}"`);
  if (e === null) return warn(line, `bad end "${en}"`);
  if (e < s) return warn(line, 'end before start');
  if (br !== '' && !/^\d+$/.test(br)) return warn(line, `bad break "${br}"`);
  const brk = br === '' ? 0 : +br;

  const key = [name, date, s, e, brk].join('|');
  if (seen.has(key)) return warn(line, 'exact duplicate of an earlier row');
  seen.add(key);

  let paid = e - s - brk;
  if (paid < 0) { console.error(`warning: line ${line}: break longer than shift, counted as 0`); paid = 0; }
  if (!days.has(name)) days.set(name, new Map());
  const d = days.get(name);
  d.set(date, (d.get(date) || 0) + paid);
});

const out = {};
for (const name of [...days.keys()].sort()) {
  let regular = 0, overtime = 0;
  for (const m of days.get(name).values()) {
    regular += Math.min(m, 480);
    overtime += Math.max(0, m - 480);
  }
  out[name] = { regular, overtime };
}
console.log(JSON.stringify(out));
