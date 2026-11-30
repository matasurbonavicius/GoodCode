#!/usr/bin/env node
// Usage: node hours.mjs shifts.csv
// Prints regular/overtime paid minutes per employee as JSON on stdout.
// Any problem in the input is reported on stderr (with line numbers) and
// nothing is printed to stdout, so bad payroll data is never half-processed.

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Parse CSV text (RFC 4180 quoting) into [{line, fields}], skipping blank lines. */
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let fields = [];
  let field = '';
  let inQuotes = false;
  let wasQuoted = false;
  let line = 1;
  let rowLine = 1;

  const endField = () => {
    fields.push(wasQuoted ? field : field.trim());
    field = '';
    wasQuoted = false;
  };
  const endRow = () => {
    endField();
    if (fields.length > 1 || fields[0] !== '') rows.push({ line: rowLine, fields });
    fields = [];
  };

  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else inQuotes = false;
      } else {
        if (c === '\n') line++;
        field += c;
      }
    } else if (c === '"' && field.trim() === '') {
      inQuotes = true;
      wasQuoted = true;
      field = '';
    } else if (c === ',') {
      endField();
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow();
      line++;
      rowLine = line;
    } else {
      field += c;
    }
  }
  if (inQuotes) throw new Error(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0 || wasQuoted) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  const valid = dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
  return valid ? s : null;
}

/** "H:MM" or "HH:MM" -> minutes since midnight, or null. */
function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseShift({ line, fields }) {
  const [employee, dateStr, startStr, endStr, breakStr] = fields;
  if (fields.length !== COLUMNS.length) {
    throw new Error(`line ${line}: expected ${COLUMNS.length} fields, found ${fields.length}`);
  }
  if (employee === '') throw new Error(`line ${line}: missing employee`);
  const date = parseDate(dateStr);
  if (date === null) throw new Error(`line ${line}: invalid date "${dateStr}"`);
  const start = parseTime(startStr);
  if (start === null) throw new Error(`line ${line}: invalid start time "${startStr}"`);
  const end = parseTime(endStr);
  if (end === null) throw new Error(`line ${line}: invalid end time "${endStr}"`);
  if (end <= start) throw new Error(`line ${line}: end ${endStr} is not after start ${startStr}`);
  if (!/^\d+$/.test(breakStr)) {
    throw new Error(`line ${line}: break_minutes must be a whole number, got "${breakStr}"`);
  }
  const breakMinutes = Number(breakStr);
  const paid = end - start - breakMinutes;
  if (!Number.isSafeInteger(breakMinutes) || paid < 0) {
    throw new Error(`line ${line}: break of ${breakStr} minutes exceeds the shift length`);
  }
  return { line, employee, date, start, end, paid };
}

function compute(text) {
  const rows = parseCsv(text);
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].fields.map((f) => f.toLowerCase());
  if (header.length !== COLUMNS.length || COLUMNS.some((c, i) => header[i] !== c)) {
    throw new Error(`line ${rows[0].line}: header must be ${COLUMNS.join(',')}`);
  }

  const errors = [];
  const shifts = [];
  for (const row of rows.slice(1)) {
    try {
      shifts.push(parseShift(row));
    } catch (e) {
      errors.push(e.message);
    }
  }

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const key = `${s.employee}\u0000${s.date}`;
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(s);
  }
  const totals = new Map();
  for (const day of byDay.values()) {
    day.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < day.length; i++) {
      if (day[i].start < day[i - 1].end) {
        errors.push(
          `line ${day[i].line}: shift overlaps the one on line ${day[i - 1].line} ` +
            `(${day[i].employee}, ${day[i].date})`,
        );
      }
    }
    const paid = day.reduce((sum, s) => sum + s.paid, 0);
    const t = totals.get(day[0].employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, REGULAR_LIMIT);
    t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    totals.set(day[0].employee, t);
  }

  if (errors.length > 0) throw new AggregateError(errors);

  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return Object.fromEntries(names.map((n) => [n, totals.get(n)]));
}

function main(argv) {
  if (argv.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    return 2;
  }
  let text;
  try {
    text = readFileSync(argv[0], 'utf8');
  } catch (e) {
    console.error(`cannot read ${argv[0]}: ${e.message}`);
    return 1;
  }
  try {
    process.stdout.write(JSON.stringify(compute(text)) + '\n');
    return 0;
  } catch (e) {
    const messages = e instanceof AggregateError ? e.errors.map((x) => x) : [e.message];
    console.error(`${argv[0]}: ${messages.length} problem(s) found, no output produced`);
    for (const m of messages) console.error(`  ${m}`);
    return 1;
  }
}

process.exitCode = main(process.argv.slice(2));
