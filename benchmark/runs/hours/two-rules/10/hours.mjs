import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class ParseError extends Error {}

// ---- CSV tokenizing (RFC 4180 subset: quotes, CRLF/LF) ----
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = []; // { line, fields }
  let fields = [], field = '', inQuotes = false, line = 1, rowLine = 1, wasQuoted = false;
  const endRow = () => {
    fields.push(field);
    rows.push({ line: rowLine, fields });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; }
        else inQuotes = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field !== '' || wasQuoted) throw new ParseError(`line ${line}: unexpected quote`);
      inQuotes = true; wasQuoted = true;
    } else if (c === ',') { fields.push(field); field = ''; wasQuoted = false; }
    else if (c === '\r' && text[i + 1] === '\n') continue;
    else if (c === '\n') { endRow(); line++; rowLine = line; }
    else field += c;
  }
  if (inQuotes) throw new ParseError(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0 || wasQuoted) endRow();
  return rows;
}

// ---- field parsers: each returns a typed value or throws ParseError ----
function parseEmployee(s) {
  const name = s.trim();
  if (name === '') throw new ParseError('employee is empty');
  return name;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s.trim());
  if (!m) throw new ParseError(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new ParseError(`date "${s}" does not exist`);
  return m[0];
}

function parseTime(s, label) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s.trim());
  if (!m) throw new ParseError(`${label} "${s}" is not a 24-hour HH:MM time`);
  const h = Number(m[1]), min = Number(m[2]);
  if (h > 23 || min > 59) throw new ParseError(`${label} "${s}" is out of range`);
  return h * 60 + min;
}

function parseBreak(s) {
  const t = s.trim();
  if (!/^\d+$/.test(t)) throw new ParseError(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(t);
  if (!Number.isSafeInteger(n)) throw new ParseError(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields) {
  if (fields.length !== COLUMNS.length)
    throw new ParseError(`expected ${COLUMNS.length} fields, got ${fields.length}`);
  const employee = parseEmployee(fields[0]);
  const date = parseDate(fields[1]);
  const start = parseTime(fields[2], 'start');
  const end = parseTime(fields[3], 'end');
  const brk = parseBreak(fields[4]);
  if (end <= start) throw new ParseError(`end ${fields[3].trim()} is not after start ${fields[2].trim()}`);
  if (brk > end - start) throw new ParseError(`break of ${brk} minutes exceeds shift length of ${end - start}`);
  return { employee, date, start, end, paid: end - start - brk };
}

// ---- whole-file parsing ----
function parseShifts(text) {
  const rows = parseCsv(text);
  if (rows.length === 0) throw [new ParseError('file is empty')];
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw [new ParseError(`line ${rows[0].line}: header must be "${COLUMNS.join(',')}"`)];

  const errors = [], shifts = [];
  let sawBlank = false;
  for (const { line, fields } of rows.slice(1)) {
    if (fields.length === 1 && fields[0].trim() === '') { sawBlank = true; continue; }
    if (sawBlank) { errors.push(new ParseError(`line ${line}: data after blank line`)); sawBlank = false; }
    try { shifts.push({ line, ...parseShift(fields) }); }
    catch (e) {
      if (!(e instanceof ParseError)) throw e;
      errors.push(new ParseError(`line ${line}: ${e.message}`));
    }
  }
  if (shifts.length === 0 && errors.length === 0) errors.push(new ParseError('no shifts in file'));

  // cross-row: shifts of one employee on one day must not overlap
  const byDay = new Map();
  for (const s of shifts) {
    const k = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(s);
  }
  for (const list of byDay.values()) {
    const sorted = [...list].sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < sorted.length; i++)
      if (sorted[i].start < sorted[i - 1].end)
        errors.push(new ParseError(
          `line ${sorted[i].line}: shift overlaps shift on line ${sorted[i - 1].line} (${sorted[i].employee}, ${sorted[i].date})`));
  }
  if (errors.length) throw errors;
  return shifts;
}

// ---- computation ----
function totals(shifts) {
  const days = new Map(); // employee -> Map(date -> paid)
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const m = days.get(s.employee);
    m.set(s.date, (m.get(s.date) ?? 0) + s.paid);
  }
  const out = [];
  for (const [employee, m] of days) {
    let regular = 0, overtime = 0;
    for (const paid of m.values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(0, paid - REGULAR_LIMIT);
    }
    out.push([employee, regular, overtime]);
  }
  return out.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
}

// Serialized by hand: plain objects would reorder numeric-like names and mishandle "__proto__".
function render(list) {
  return '{' + list.map(([n, r, o]) =>
    `${JSON.stringify(n)}: {"regular": ${r}, "overtime": ${o}}`).join(', ') + '}';
}

function main(argv) {
  if (argv.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    return 2;
  }
  let text;
  try { text = readFileSync(argv[0], 'utf8'); }
  catch (e) { console.error(`error: cannot read ${argv[0]}: ${e.message}`); return 1; }
  if (text.includes('�')) {
    console.error('error: file is not valid UTF-8');
    return 1;
  }
  try {
    console.log(render(totals(parseShifts(text))));
    return 0;
  } catch (e) {
    const errs = Array.isArray(e) ? e : [e];
    if (!errs.every((x) => x instanceof ParseError)) throw e;
    for (const x of errs) console.error(`error: ${argv[0]}: ${x.message}`);
    return 1;
  }
}

process.exitCode = main(process.argv.slice(2));
