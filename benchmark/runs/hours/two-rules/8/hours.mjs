import { readFileSync } from 'node:fs';

const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];
const REGULAR_LIMIT = 480;

class ParseError extends Error {}

// Minimal RFC-4180 style parser: returns [{line, fields}] (line = 1-based start line).
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, rowLine = 1;
  const endRow = () => {
    fields.push(field);
    rows.push({ line: rowLine, fields, blank: fields.length === 1 && fields[0] === '' && !wasQuoted });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field !== '' || wasQuoted) throw new ParseError(`line ${line}: unexpected quote inside field`);
      quoted = true; wasQuoted = true;
    } else if (c === ',') {
      fields.push(field); field = ''; wasQuoted = false;
    } else if (c === '\r' && text[i + 1] === '\n') {
      // handled by the following \n
    } else if (c === '\n') {
      endRow(); line++; rowLine = line;
    } else {
      if (wasQuoted) throw new ParseError(`line ${line}: text after closing quote`);
      field += c;
    }
  }
  if (quoted) throw new ParseError(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0 || wasQuoted) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new ParseError(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new ParseError(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new ParseError(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) throw new ParseError(`${name} "${s}" is out of range`);
  return h * 60 + mi;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new ParseError(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new ParseError(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields) {
  if (fields.length !== COLUMNS.length)
    throw new ParseError(`expected ${COLUMNS.length} fields, found ${fields.length}`);
  const [rawEmp, rawDate, rawStart, rawEnd, rawBreak] = fields.map((f) => f.trim());
  if (rawEmp === '') throw new ParseError('employee is empty');
  const date = parseDate(rawDate);
  const start = parseTime(rawStart, 'start');
  const end = parseTime(rawEnd, 'end');
  if (end <= start) throw new ParseError(`end ${rawEnd} is not after start ${rawStart}`);
  const brk = parseBreak(rawBreak);
  const paid = end - start - brk;
  if (paid < 0) throw new ParseError(`break of ${brk} min exceeds shift length of ${end - start} min`);
  return { employee: rawEmp, date, start, end, paid };
}

function load(path) {
  const rows = parseCsv(readFileSync(path, 'utf8'));
  const errors = [];
  if (rows.length === 0) throw new ParseError('file is empty (no header row)');
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw new ParseError(`line 1: header must be exactly "${COLUMNS.join(',')}"`);

  const shifts = [];
  rows.slice(1).forEach((row, idx, arr) => {
    if (row.blank) {
      if (idx === arr.length - 1) return; // tolerate only a trailing blank line
      errors.push(`line ${row.line}: blank line`);
      return;
    }
    try {
      shifts.push({ ...parseShift(row.fields), line: row.line });
    } catch (e) {
      if (!(e instanceof ParseError)) throw e;
      errors.push(`line ${row.line}: ${e.message}`);
    }
  });

  // overlaps between shifts of the same employee on the same day
  const byDay = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(s);
  }
  for (const list of byDay.values()) {
    const sorted = [...list].sort((a, b) => a.start - b.start || a.line - b.line);
    for (let i = 1; i < sorted.length; i++) {
      if (sorted[i].start < sorted[i - 1].end)
        errors.push(`line ${sorted[i].line}: shift overlaps shift on line ${sorted[i - 1].line} (${sorted[i].employee}, ${sorted[i].date})`);
    }
  }
  if (errors.length) throw new ParseError(errors.join('\n'));
  return shifts;
}

function compute(shifts) {
  const days = new Map(); // employee -> Map(date -> paid)
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const m = days.get(s.employee);
    m.set(s.date, (m.get(s.date) ?? 0) + s.paid);
  }
  const out = {};
  for (const name of [...days.keys()].sort()) {
    let regular = 0, overtime = 0;
    for (const paid of days.get(name).values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    out[name] = { regular, overtime };
  }
  return out;
}

const args = process.argv.slice(2);
if (args.length !== 1) {
  console.error('usage: node hours.mjs shifts.csv');
  process.exit(2);
}
try {
  process.stdout.write(JSON.stringify(compute(load(args[0]))) + '\n');
} catch (e) {
  if (e instanceof ParseError || e?.code === 'ENOENT' || e?.code === 'EISDIR' || e?.code === 'EACCES') {
    console.error(`error: ${e instanceof ParseError ? e.message : `cannot read ${args[0]}: ${e.message}`}`);
    process.exit(1);
  }
  throw e;
}
