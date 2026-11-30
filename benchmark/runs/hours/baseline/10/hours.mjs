import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

let text = readFileSync(file, 'utf8').replace(/^﻿/, '');

// Minimal RFC-4180 CSV parser (quotes, CRLF/LF/CR, auto-detected ; or , delimiter)
function parseCsv(s) {
  const first = s.split(/\r\n|\n|\r/)[0] || '';
  const delim = (first.match(/;/g) || []).length > (first.match(/,/g) || []).length ? ';' : ',';
  const rows = []; let row = [], f = '', q = false, any = false;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (q) {
      if (c === '"') { if (s[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else f += c;
    } else if (c === '"') { q = true; any = true; }
    else if (c === delim) { row.push(f); f = ''; any = true; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && s[i + 1] === '\n') i++;
      if (any || f !== '') { row.push(f); rows.push(row); }
      row = []; f = ''; any = false;
    } else { f += c; any = true; }
  }
  if (any || f !== '') { row.push(f); rows.push(row); }
  return rows;
}

const warn = (line, msg) => console.error(`warning: row ${line}: ${msg} (skipped)`);
const rows = parseCsv(text).filter(r => r.some(c => c.trim() !== ''));
if (!rows.length) { console.log('{}'); process.exit(0); }

const norm = h => h.trim().toLowerCase().replace(/[\s-]+/g, '_');
let idx = { employee: 0, date: 1, start: 2, end: 3, break_minutes: 4 };
const header = rows[0].map(norm);
if (header.includes('employee') && header.includes('date')) {
  for (const k of Object.keys(idx)) {
    const j = header.indexOf(k);
    if (j >= 0) idx[k] = j;
  }
  rows.shift();
}

function parseTime(t) {
  const m = /^(\d{1,2}):(\d{2})(?::\d{2})?$/.exec(t.trim());
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  if (h > 24 || mi > 59 || (h === 24 && mi > 0)) return null;
  return h * 60 + mi;
}
function parseDate(d) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(d.trim());
  if (!m) return null;
  const dt = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (dt.getUTCMonth() !== +m[2] - 1 || dt.getUTCDate() !== +m[3]) return null;
  return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
}

const days = new Map();   // key -> {name, perDay: Map(date -> minutes)}
const seen = new Set();
rows.forEach((r, n) => {
  const line = n + 2;
  const get = k => (r[idx[k]] ?? '').trim();
  const name = get('employee').replace(/\s+/g, ' ');
  if (!name) return warn(line, 'missing employee');
  const date = parseDate(get('date'));
  if (!date) return warn(line, `bad date "${get('date')}"`);
  const s = parseTime(get('start')), e = parseTime(get('end'));
  if (s === null) return warn(line, `bad start "${get('start')}"`);
  if (e === null) return warn(line, `bad end "${get('end')}"`);
  if (e <= s) return warn(line, 'end is not after start');
  const braw = get('break_minutes');
  let b = 0;
  if (braw !== '') {
    if (!/^\d+(\.0+)?$/.test(braw)) return warn(line, `bad break "${braw}"`);
    b = Math.floor(+braw);
  }
  const key = name.toLowerCase();
  const sig = [key, date, s, e, b].join('|');
  if (seen.has(sig)) { console.error(`warning: row ${line}: exact duplicate of an earlier row (skipped)`); return; }
  seen.add(sig);
  const paid = Math.max(0, e - s - b);
  if (b > e - s) console.error(`warning: row ${line}: break exceeds shift length; paid time set to 0`);
  if (!days.has(key)) days.set(key, { name, perDay: new Map() });
  const pd = days.get(key).perDay;
  pd.set(date, (pd.get(date) || 0) + paid);
});

const out = {};
const emps = [...days.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
for (const { name, perDay } of emps) {
  let regular = 0, overtime = 0;
  for (const m of perDay.values()) { regular += Math.min(m, 480); overtime += Math.max(0, m - 480); }
  out[name] = { regular, overtime };
}
console.log(JSON.stringify(out));
