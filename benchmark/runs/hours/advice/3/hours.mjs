#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

/** Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR line ends. */
function parseCsv(text) {
  const rows = []; // { line, fields }
  let fields = [];
  let field = '';
  let inQuotes = false;
  let line = 1;
  let rowLine = 1;

  const endRow = () => {
    fields.push(field);
    // Skip completely blank lines.
    if (!(fields.length === 1 && fields[0].trim() === '')) {
      rows.push({ line: rowLine, fields });
    }
    fields = [];
    field = '';
  };

  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        if (c === '\n') line++;
        field += c;
      }
    } else if (c === '"' && field.trim() === '') {
      field = '';
      inQuotes = true;
    } else if (c === ',') {
      fields.push(field);
      field = '';
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow();
      line++;
      rowLine = line;
    } else {
      field += c;
    }
  }
  if (inQuotes) throw new InputError(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0) endRow();
  return rows;
}

function parseDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
    return null;
  }
  return value;
}

/** Returns minutes since midnight, or null if not a valid 24-hour HH:MM time. */
function parseTime(value) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseRow({ line, fields }, index) {
  const get = (name) => (fields[index[name]] ?? '').trim();
  const fail = (msg) => {
    throw new InputError(`line ${line}: ${msg}`);
  };

  if (fields.length !== Object.keys(index).length) {
    fail(`expected ${Object.keys(index).length} fields, found ${fields.length}`);
  }
  const employee = get('employee');
  if (!employee) fail('missing employee');

  const date = parseDate(get('date'));
  if (!date) fail(`invalid date "${get('date')}" (expected YYYY-MM-DD)`);

  const start = parseTime(get('start'));
  if (start === null) fail(`invalid start time "${get('start')}" (expected HH:MM)`);
  const end = parseTime(get('end'));
  if (end === null) fail(`invalid end time "${get('end')}" (expected HH:MM)`);
  if (end <= start) fail(`end ${get('end')} is not after start ${get('start')}`);

  const rawBreak = get('break_minutes');
  if (!/^\d+$/.test(rawBreak)) {
    fail(`invalid break_minutes "${rawBreak}" (expected a whole number)`);
  }
  const breakMinutes = Number(rawBreak);
  const paid = end - start - breakMinutes;
  if (paid < 0) fail(`break of ${breakMinutes} min exceeds shift length of ${end - start} min`);

  return { line, employee, date, start, end, paid };
}

function readShifts(path) {
  let text;
  try {
    text = readFileSync(path, 'utf8');
  } catch (err) {
    throw new InputError(`cannot read ${path}: ${err.code ?? err.message}`);
  }
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1); // strip BOM

  const rows = parseCsv(text);
  if (rows.length === 0) throw new InputError('file is empty');

  const header = rows[0].fields.map((h) => h.trim().toLowerCase());
  const index = {};
  for (const col of COLUMNS) {
    const pos = header.indexOf(col);
    if (pos === -1) throw new InputError(`missing column "${col}" in header`);
    if (header.indexOf(col, pos + 1) !== -1) throw new InputError(`duplicate column "${col}"`);
    index[col] = pos;
  }
  if (header.length !== COLUMNS.length) {
    throw new InputError(`header must have exactly the columns: ${COLUMNS.join(', ')}`);
  }

  const shifts = [];
  const errors = [];
  for (const row of rows.slice(1)) {
    try {
      shifts.push(parseRow(row, index));
    } catch (err) {
      if (!(err instanceof InputError)) throw err;
      errors.push(err.message);
    }
  }
  if (errors.length > 0) throw new InputError(errors.join('\n'));
  return shifts;
}

function compute(shifts) {
  // employee -> date -> shifts
  const byEmployee = new Map();
  for (const s of shifts) {
    if (!byEmployee.has(s.employee)) byEmployee.set(s.employee, new Map());
    const days = byEmployee.get(s.employee);
    if (!days.has(s.date)) days.set(s.date, []);
    days.get(s.date).push(s);
  }

  const errors = [];
  const totals = new Map();
  for (const [employee, days] of byEmployee) {
    let regular = 0;
    let overtime = 0;
    for (const [date, list] of days) {
      list.sort((a, b) => a.start - b.start);
      for (let i = 1; i < list.length; i++) {
        if (list[i].start < list[i - 1].end) {
          errors.push(
            `lines ${list[i - 1].line} and ${list[i].line}: overlapping shifts for ${employee} on ${date}`,
          );
        }
      }
      const paid = list.reduce((sum, s) => sum + s.paid, 0);
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.set(employee, { regular, overtime });
  }
  if (errors.length > 0) throw new InputError(errors.join('\n'));
  return totals;
}

function main(argv) {
  if (argv.length !== 1) {
    throw new InputError('usage: node hours.mjs <shifts.csv>');
  }
  const totals = compute(readShifts(argv[0]));
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  // Object.fromEntries defines own properties, so names like "__proto__" are safe.
  const result = Object.fromEntries(names.map((n) => [n, totals.get(n)]));
  process.stdout.write(JSON.stringify(result) + '\n');
}

try {
  main(process.argv.slice(2));
} catch (err) {
  if (!(err instanceof InputError)) throw err;
  process.stderr.write(`error: ${err.message}\n`);
  process.exitCode = 1;
}
