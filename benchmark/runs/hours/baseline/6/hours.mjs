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
  return rows.filter(r => r.some(x => x.trim() !== ''));
}

const rows = parseCsv(text);
const warn = (n, m) => console.error(`warning: line ${n}: ${m} (skipped)`);

const header = rows.shift()?.map(h => h.trim().toLowerCase()) ?? [];
const idx = Object.fromEntries(['employee', 'date', 'start', 'end', 'break_minutes'].map(k => [k, header.indexOf(k)]));
if (Object.values(idx).some(i => i < 0)) { console.error('error: missing required header columns'); process.exit(1); }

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

const names = new Map();   // key -> display name
const days = new Map();    // key -> Map(date -> paid minutes)
const seen = new Set();

rows.forEach((r, i) => {
  const n = i + 2;
  const get = k => (r[idx[k]] ?? '').trim();
  const name = get('employee').replace(/\s+/g, ' ');
  if (!name) return warn(n, 'missing employee');
  const date = parseDate(get('date'));
  if (!date) return warn(n, `bad date "${get('date')}"`);
  const s = parseTime(get('start')), e = parseTime(get('end'));
  if (s === null || e === null) return warn(n, `bad time "${get('start')}"-"${get('end')}"`);
  const bs = get('break_minutes');
  let br = 0;
  if (bs !== '') {
    if (!/^\d+(\.0+)?$/.test(bs)) return warn(n, `bad break "${bs}"`);
    br = Math.floor(+bs);
  }
  if (e <= s) return warn(n, 'end is not after start');
  const paid = e - s - br;
  if (paid < 0) return warn(n, 'break longer than shift');

  const key = name.toLowerCase();
  const dup = [key, date, s, e, br].join('|');
  if (seen.has(dup)) return warn(n, 'exact duplicate of an earlier row');
  seen.add(dup);

  if (!names.has(key)) { names.set(key, name); days.set(key, new Map()); }
  const d = days.get(key);
  d.set(date, (d.get(date) ?? 0) + paid);
});

const out = {};
const keys = [...names.keys()].sort((a, b) => (names.get(a) < names.get(b) ? -1 : names.get(a) > names.get(b) ? 1 : 0));
for (const k of keys) {
  let regular = 0, overtime = 0;
  for (const m of days.get(k).values()) { regular += Math.min(m, 480); overtime += Math.max(0, m - 480); }
  out[names.get(k)] = { regular, overtime };
}
console.log(JSON.stringify(out));
