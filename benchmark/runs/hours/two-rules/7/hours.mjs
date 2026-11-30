import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

// Minimal RFC-4180 style parser: returns [{line, fields}] with blank lines skipped.
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, start = 1;
  const endRow = () => {
    fields.push(field);
    if (!(fields.length === 1 && fields[0].trim() === '' && !wasQuoted)) rows.push({ line: start, fields });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field.trim() !== '') throw new InputError(`line ${line}: unexpected quote inside a field`);
      quoted = true; wasQuoted = true; field = '';
    } else if (c === ',') { fields.push(field); field = ''; wasQuoted = false; }
    else if (c === '\r' && text[i + 1] === '\n') continue;
    else if (c === '\n' || c === '\r') { endRow(); line++; start = line; }
    else field += c;
  }
  if (quoted) throw new InputError(`line ${start}: unterminated quoted field`);
  if (field !== '' || fields.length > 0) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new Error(`date "${s}" is not in YYYY-MM-DD form`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new Error(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new Error(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) throw new Error(`${name} "${s}" is not a valid time of day`);
  return h * 60 + mi;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new Error(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new Error(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift({ line, fields }) {
  const [employee, date, start, end, brk] = fields.map((f) => f.trim());
  try {
    if (employee === '') throw new Error('employee is empty');
    const shift = {
      line, employee,
      date: parseDate(date),
      start: parseTime(start, 'start'),
      end: parseTime(end, 'end'),
      brk: parseBreak(brk),
    };
    if (shift.end <= shift.start) throw new Error(`end ${end} is not after start ${start}`);
    if (shift.brk > shift.end - shift.start)
      throw new Error(`break of ${shift.brk} minutes is longer than the shift (${shift.end - shift.start} minutes)`);
    return shift;
  } catch (e) {
    throw new InputError(`line ${line}: ${e.message}`);
  }
}

function parseShifts(text) {
  const rows = parseCsv(text);
  if (rows.length === 0) throw new InputError('file is empty: expected a header row');
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw new InputError(`line ${rows[0].line}: header must be exactly "${COLUMNS.join(',')}"`);
  const errors = [];
  const shifts = [];
  for (const row of rows.slice(1)) {
    if (row.fields.length !== COLUMNS.length) {
      errors.push(`line ${row.line}: expected ${COLUMNS.length} columns, found ${row.fields.length}`);
      continue;
    }
    try { shifts.push(parseShift(row)); } catch (e) {
      if (!(e instanceof InputError)) throw e;
      errors.push(e.message);
    }
  }
  if (errors.length) throw new InputError(errors.join('\n'));
  if (shifts.length === 0) throw new InputError('file has a header but no shifts');
  return shifts;
}

function compute(shifts) {
  const byDay = new Map(); // employee -> date -> shifts
  for (const s of shifts) {
    if (!byDay.has(s.employee)) byDay.set(s.employee, new Map());
    const days = byDay.get(s.employee);
    if (!days.has(s.date)) days.set(s.date, []);
    days.get(s.date).push(s);
  }
  const errors = [];
  const totals = new Map();
  for (const [employee, days] of byDay) {
    let regular = 0, overtime = 0;
    for (const [date, list] of days) {
      const sorted = [...list].sort((a, b) => a.start - b.start);
      for (let i = 1; i < sorted.length; i++) {
        if (sorted[i].start < sorted[i - 1].end)
          errors.push(`lines ${sorted[i - 1].line} and ${sorted[i].line}: shifts of ${employee} on ${date} overlap`);
      }
      const paid = sorted.reduce((n, s) => n + (s.end - s.start - s.brk), 0);
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.set(employee, { regular, overtime });
  }
  if (errors.length) throw new InputError(errors.join('\n'));
  return totals;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) throw new InputError('usage: node hours.mjs shifts.csv');
  let text;
  try { text = readFileSync(args[0], 'utf8'); } catch (e) {
    throw new InputError(`cannot read ${args[0]}: ${e.message}`);
  }
  if (text.includes('�')) throw new InputError(`${args[0]} is not valid UTF-8`);
  const totals = compute(parseShifts(text));
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const body = names.map((n) => {
    const t = totals.get(n);
    return `${JSON.stringify(n)}: {"regular": ${t.regular}, "overtime": ${t.overtime}}`;
  });
  process.stdout.write(`{${body.join(', ')}}\n`);
}

try { main(); } catch (e) {
  if (!(e instanceof InputError)) throw e;
  process.stderr.write(`error: ${e.message}\n`);
  process.exit(1);
}
