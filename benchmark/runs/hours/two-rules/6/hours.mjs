import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

// Minimal RFC 4180 style parser: quoted fields, CRLF/LF. Returns [{line, fields}].
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, startLine = 1;
  const endRow = () => {
    fields.push(field);
    rows.push({ line: startLine, fields });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field !== '' || wasQuoted) throw new InputError(`line ${line}: unexpected quote`);
      quoted = true; wasQuoted = true;
    } else if (c === ',') {
      fields.push(field); field = ''; wasQuoted = false;
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow(); line++; startLine = line;
    } else {
      if (wasQuoted) throw new InputError(`line ${line}: text after closing quote`);
      field += c;
    }
  }
  if (quoted) throw new InputError(`line ${startLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0 || wasQuoted) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new Error(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new Error(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new Error(`${name} "${s}" is not a 24-hour HH:MM time`);
  const [h, mi] = [+m[1], +m[2]];
  if (h > 23 || mi > 59) throw new Error(`${name} "${s}" is out of range`);
  return h * 60 + mi;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new Error(`break_minutes "${s}" is not a whole number of minutes`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new Error(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields) {
  if (fields.length !== COLUMNS.length)
    throw new Error(`expected ${COLUMNS.length} columns, found ${fields.length}`);
  const [rawName, rawDate, rawStart, rawEnd, rawBreak] = fields.map((f) => f.trim());
  if (rawName === '') throw new Error('employee is empty');
  const date = parseDate(rawDate);
  const start = parseTime(rawStart, 'start');
  const end = parseTime(rawEnd, 'end');
  if (end <= start) throw new Error(`end ${rawEnd} is not after start ${rawStart}`);
  const brk = parseBreak(rawBreak);
  const duration = end - start;
  if (brk >= duration) throw new Error(`break of ${brk} min leaves no paid time in a ${duration} min shift`);
  return { employee: rawName, date, start, end, paid: duration - brk };
}

function parseShifts(text) {
  const rows = parseCsv(text);
  if (rows.length === 0) throw new InputError('file is empty (no header)');
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw new InputError(`line 1: header must be ${COLUMNS.join(',')}`);

  const shifts = [], errors = [];
  for (const { line, fields } of rows.slice(1)) {
    try {
      shifts.push({ line, ...parseShift(fields) });
    } catch (e) {
      errors.push(`line ${line}: ${e.message}`);
    }
  }
  if (errors.length) throw new InputError(errors.join('\n'));

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const k = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(s);
  }
  for (const list of byDay.values()) {
    list.sort((a, b) => a.start - b.start);
    for (let i = 1; i < list.length; i++) {
      const p = list[i - 1], c = list[i];
      if (c.start < p.end)
        errors.push(`line ${c.line}: shift overlaps the shift on line ${p.line} (${c.employee}, ${c.date})`);
    }
  }
  if (errors.length) throw new InputError(errors.join('\n'));
  return shifts;
}

function compute(shifts) {
  const days = new Map(); // employee -> Map(date -> paid)
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const d = days.get(s.employee);
    d.set(s.date, (d.get(s.date) ?? 0) + s.paid);
  }
  const names = [...days.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return names.map((name) => {
    let regular = 0, overtime = 0;
    for (const paid of days.get(name).values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    return [name, { regular, overtime }];
  });
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) throw new InputError('usage: node hours.mjs shifts.csv');
  let text;
  try {
    text = readFileSync(args[0], 'utf8');
  } catch (e) {
    throw new InputError(`cannot read ${args[0]}: ${e.message}`);
  }
  if (text.includes('�')) throw new InputError('file is not valid UTF-8');
  const out = compute(parseShifts(text))
    .map(([n, t]) => `${JSON.stringify(n)}: ${JSON.stringify(t)}`)
    .join(', ');
  process.stdout.write(`{${out}}\n`);
}

try {
  main();
} catch (e) {
  if (!(e instanceof InputError)) throw e;
  process.stderr.write(`error: ${e.message}\n`);
  process.exit(1);
}
