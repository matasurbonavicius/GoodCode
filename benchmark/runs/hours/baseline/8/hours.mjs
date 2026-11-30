import { readFileSync } from 'node:fs';

const file = process.argv[2];
if (!file) { console.error('usage: node hours.mjs shifts.csv'); process.exit(2); }

const warn = (line, msg) => console.error(`warning: line ${line}: ${msg} (row skipped)`);

// Minimal CSV parser: quotes, escaped quotes, CRLF/LF/CR, returns [{line, cells}]
function parseCsv(text) {
  const rows = [];
  let row = [], cell = '', q = false, line = 1, start = 1;
  const endRow = () => { row.push(cell); rows.push({ line: start, cells: row }); row = []; cell = ''; };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
      else { if (c === '\n') line++; cell += c; }
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow(); line++; start = line;
    } else cell += c;
  }
  if (cell !== '' || row.length) endRow();
  return rows;
}

let text = readFileSync(file, 'utf8');
if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
const rows = parseCsv(text).filter(r => r.cells.some(c => c.trim() !== ''));
if (!rows.length) { console.log('{}'); process.exit(0); }

const header = rows[0].cells.map(h => h.trim().toLowerCase());
const col = {};
for (const k of ['employee', 'date', 'start', 'end', 'break_minutes']) {
  col[k] = header.indexOf(k);
  if (col[k] < 0) { console.error(`error: missing column "${k}"`); process.exit(1); }
}

const parseTime = s => {
  const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(s);
  if (!m) return null;
  const h = +m[1], mi = +m[2];
  if (h > 24 || mi > 59 || (h === 24 && mi > 0)) return null;
  return h * 60 + mi;
};
const validDate = s => {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (d.getUTCFullYear() !== +m[1] || d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]) return null;
  return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
};

const people = new Map(); // key -> { name, days: Map(date -> {paid, spans}) }
for (const { line, cells } of rows.slice(1)) {
  const get = k => (cells[col[k]] ?? '').trim();
  const name = get('employee').replace(/\s+/g, ' ');
  if (!name) { warn(line, 'missing employee'); continue; }
  const date = validDate(get('date'));
  if (!date) { warn(line, `bad date "${get('date')}"`); continue; }
  const s = parseTime(get('start')), e = parseTime(get('end'));
  if (s === null || e === null) { warn(line, `bad time "${get('start')}"-"${get('end')}"`); continue; }
  if (e <= s) { warn(line, 'end is not after start'); continue; }
  const bs = get('break_minutes');
  let brk = 0;
  if (bs !== '') {
    if (!/^\d+(\.0+)?$/.test(bs)) { warn(line, `bad break "${bs}"`); continue; }
    brk = Math.floor(Number(bs));
  }
  let paid = e - s - brk;
  if (paid < 0) { console.error(`warning: line ${line}: break exceeds shift, counted as 0 paid`); paid = 0; }

  const key = name.toLowerCase();
  if (!people.has(key)) people.set(key, { name, days: new Map() });
  const p = people.get(key);
  if (!p.days.has(date)) p.days.set(date, { paid: 0, spans: [] });
  const d = p.days.get(date);
  if (d.spans.some(([a, b]) => s < b && a < e)) console.error(`warning: line ${line}: ${name} ${date} overlaps another shift`);
  d.spans.push([s, e]);
  d.paid += paid;
}

const out = {};
const sorted = [...people.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
for (const p of sorted) {
  let regular = 0, overtime = 0;
  for (const d of p.days.values()) {
    regular += Math.min(d.paid, 480);
    overtime += Math.max(d.paid - 480, 0);
  }
  out[p.name] = { regular, overtime };
}
console.log(JSON.stringify(out));
