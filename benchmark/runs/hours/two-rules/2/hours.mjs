import { readFileSync } from 'node:fs';

const DAY_REGULAR = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class RowError extends Error {}

// Minimal RFC-4180 style parser: returns [{line, fields}] (blank lines skipped).
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, startLine = 1;
  const endRow = () => {
    fields.push(field);
    if (!(fields.length === 1 && fields[0].trim() === '' && !wasQuoted)) rows.push({ line: startLine, fields });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"' && field === '') { quoted = true; wasQuoted = true; }
    else if (c === ',') { fields.push(field); field = ''; }
    else if (c === '\r' || c === '\n') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow(); line++; startLine = line;
    } else field += c;
  }
  if (quoted) throw new RowError(`line ${startLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new RowError(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new RowError(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new RowError(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], min = +m[2];
  if (h > 23 || min > 59) throw new RowError(`${name} "${s}" is out of range (00:00-23:59)`);
  return h * 60 + min;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new RowError(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new RowError(`break_minutes "${s}" is too large`);
  return n;
}

function parseRow({ fields }) {
  if (fields.length !== COLUMNS.length)
    throw new RowError(`expected ${COLUMNS.length} columns, found ${fields.length}`);
  const [emp, date, start, end, brk] = fields.map((f) => f.trim());
  if (emp === '') throw new RowError('employee is empty');
  const shift = {
    employee: emp,
    date: parseDate(date),
    start: parseTime(start, 'start'),
    end: parseTime(end, 'end'),
    brk: parseBreak(brk),
  };
  if (shift.end <= shift.start) throw new RowError(`end ${end} is not after start ${start}`);
  const span = shift.end - shift.start;
  if (shift.brk >= span) throw new RowError(`break of ${shift.brk} min leaves no paid time in a ${span} min shift`);
  shift.paid = span - shift.brk;
  return shift;
}

function compute(text) {
  const rows = parseCsv(text);
  if (rows.length === 0) throw new RowError('file is empty');
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw new RowError(`line ${rows[0].line}: header must be exactly "${COLUMNS.join(',')}"`);

  const errors = [];
  const shifts = [];
  for (const row of rows.slice(1)) {
    try { shifts.push({ ...parseRow(row), line: row.line }); }
    catch (e) {
      if (!(e instanceof RowError)) throw e;
      errors.push(`line ${row.line}: ${e.message}`);
    }
  }

  // Overlap check per employee+day.
  const byDay = new Map();
  for (const s of shifts) {
    const k = `${s.employee}\u0000${s.date}`;
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(s);
  }
  for (const list of byDay.values()) {
    list.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < list.length; i++) {
      if (list[i].start < list[i - 1].end)
        errors.push(`line ${list[i].line}: shift overlaps the one on line ${list[i - 1].line} (${list[i].employee}, ${list[i].date})`);
    }
  }
  if (shifts.length === 0 && errors.length === 0) throw new RowError('file has no shifts');
  if (errors.length) throw Object.assign(new RowError(errors.join('\n')), { multi: true });

  const totals = new Map();
  for (const list of byDay.values()) {
    const paid = list.reduce((a, s) => a + s.paid, 0);
    const emp = list[0].employee;
    const t = totals.get(emp) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, DAY_REGULAR);
    t.overtime += Math.max(0, paid - DAY_REGULAR);
    totals.set(emp, t);
  }
  const out = {};
  for (const name of [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))) out[name] = totals.get(name);
  return out;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    process.exit(2);
  }
  let text;
  try { text = readFileSync(args[0], 'utf8'); }
  catch (e) { console.error(`error: cannot read ${args[0]}: ${e.message}`); process.exit(1); }
  try {
    console.log(JSON.stringify(compute(text)));
  } catch (e) {
    if (!(e instanceof RowError)) throw e;
    console.error(`error: ${args[0]}:\n${e.message}`);
    process.exit(1);
  }
}
main();
