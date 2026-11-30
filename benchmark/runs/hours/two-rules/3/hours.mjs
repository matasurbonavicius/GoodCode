#!/usr/bin/env node
import { readFileSync } from 'node:fs';

const DAY_REGULAR = 480;
const HEADER = ['employee', 'date', 'start', 'end', 'break_minutes'];

class ParseError extends Error {}

// Minimal RFC-4180 CSV reader. Returns [{line, fields}].
function readCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, rowLine = 1;
  const endRow = () => {
    fields.push(field);
    rows.push({ line: rowLine, fields });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field !== '' || wasQuoted) throw new ParseError(`line ${line}: unexpected quote`);
      quoted = true; wasQuoted = true;
    } else if (c === ',') {
      fields.push(field); field = ''; wasQuoted = false;
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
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
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new ParseError(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new ParseError(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], min = +m[2];
  if (h > 23 || min > 59) throw new ParseError(`${name} "${s}" is out of range`);
  return h * 60 + min;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new ParseError(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new ParseError(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields) {
  if (fields.length !== HEADER.length)
    throw new ParseError(`expected ${HEADER.length} columns, found ${fields.length}`);
  const [employee, date, start, end, brk] = fields.map((f) => f.trim());
  if (employee === '') throw new ParseError('employee is empty');
  const shift = {
    employee,
    date: parseDate(date),
    start: parseTime(start, 'start'),
    end: parseTime(end, 'end'),
    brk: parseBreak(brk),
  };
  if (shift.end <= shift.start) throw new ParseError(`end ${end} is not after start ${start}`);
  shift.paid = shift.end - shift.start - shift.brk;
  if (shift.paid < 0)
    throw new ParseError(`break of ${shift.brk} minutes exceeds shift length of ${shift.end - shift.start}`);
  return shift;
}

function parseFile(text) {
  const rows = readCsv(text);
  if (rows.length === 0) throw new ParseError('file is empty');
  const header = rows[0].fields.map((f) => f.trim());
  if (header.join(',') !== HEADER.join(','))
    throw new ParseError(`line ${rows[0].line}: header must be ${HEADER.join(',')}`);
  const shifts = [], errors = [];
  for (const { line, fields } of rows.slice(1)) {
    try { shifts.push({ line, ...parseShift(fields) }); }
    catch (e) {
      if (!(e instanceof ParseError)) throw e;
      errors.push(`line ${line}: ${e.message}`);
    }
  }
  if (errors.length) throw new ParseError(errors.join('\n'));
  return shifts;
}

function total(shifts) {
  // Reject overlapping shifts of the same employee on the same day.
  const days = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!days.has(key)) days.set(key, []);
    days.get(key).push(s);
  }
  const errors = [];
  const perEmployee = new Map();
  for (const list of days.values()) {
    const sorted = [...list].sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < sorted.length; i++) {
      if (sorted[i].start < sorted[i - 1].end)
        errors.push(`line ${sorted[i].line}: shift overlaps the one on line ${sorted[i - 1].line} (${sorted[i].employee}, ${sorted[i].date})`);
    }
    const paid = list.reduce((a, s) => a + s.paid, 0);
    const t = perEmployee.get(list[0].employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, DAY_REGULAR);
    t.overtime += Math.max(paid - DAY_REGULAR, 0);
    perEmployee.set(list[0].employee, t);
  }
  if (errors.length) throw new ParseError(errors.join('\n'));
  return perEmployee;
}

function render(perEmployee) {
  // Built by hand: object keys like "1" would be reordered by JS.
  const names = [...perEmployee.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return '{' + names.map((n) => {
    const t = perEmployee.get(n);
    return `${JSON.stringify(n)}: {"regular": ${t.regular}, "overtime": ${t.overtime}}`;
  }).join(', ') + '}';
}

function main(argv) {
  if (argv.length !== 1) throw new ParseError('usage: node hours.mjs shifts.csv');
  let text;
  try { text = readFileSync(argv[0], { encoding: 'utf8', flag: 'r' }); }
  catch (e) { throw new ParseError(`cannot read ${argv[0]}: ${e.message}`); }
  if (text.includes('�')) throw new ParseError(`${argv[0]} is not valid UTF-8`);
  process.stdout.write(render(total(parseFile(text))) + '\n');
}

try { main(process.argv.slice(2)); }
catch (e) {
  if (!(e instanceof ParseError)) throw e;
  process.stderr.write(`error: ${e.message}\n`);
  process.exit(1);
}
