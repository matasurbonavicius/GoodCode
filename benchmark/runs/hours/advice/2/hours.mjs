#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
// Usage: node hours.mjs shifts.csv
import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const HEADER = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

/** Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR. */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  let line = 1;
  let rowLine = 1;
  let wasQuoted = false;

  const endField = () => {
    row.push(field);
    field = '';
    wasQuoted = false;
  };
  const endRow = () => {
    endField();
    rows.push({ line: rowLine, cells: row });
    row = [];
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
    } else if (c === '"' && field.trim() === '' && !wasQuoted) {
      field = '';
      inQuotes = true;
      wasQuoted = true;
    } else if (c === ',') {
      endField();
    } else if (c === '\r' || c === '\n') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow();
      line++;
      rowLine = line;
    } else {
      field += c;
    }
  }
  if (inQuotes) throw new InputError(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || row.length > 0) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  const ok = dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
  return ok ? s : null;
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

/** Returns {shifts, errors}. Every problem is collected so they can be fixed in one pass. */
function parseShifts(text) {
  const errors = [];
  const shifts = [];
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);

  const rows = parseCsv(text).filter((r) => r.cells.some((c) => c.trim() !== ''));
  if (rows.length === 0) throw new InputError('file is empty');

  const header = rows[0].cells.map((c) => c.trim().toLowerCase());
  if (header.length !== HEADER.length || HEADER.some((h, i) => h !== header[i])) {
    throw new InputError(`line ${rows[0].line}: expected header "${HEADER.join(',')}"`);
  }

  for (const { line, cells } of rows.slice(1)) {
    const fail = (msg) => errors.push(`line ${line}: ${msg}`);
    if (cells.length !== HEADER.length) {
      fail(`expected ${HEADER.length} columns, found ${cells.length}`);
      continue;
    }
    const [employee, dateRaw, startRaw, endRaw, breakRaw] = cells.map((c) => c.trim());

    const problems = [];
    if (employee === '') problems.push('employee is empty');
    const date = parseDate(dateRaw);
    if (date === null) problems.push(`invalid date "${dateRaw}"`);
    const start = parseTime(startRaw);
    if (start === null) problems.push(`invalid start time "${startRaw}"`);
    const end = parseTime(endRaw);
    if (end === null) problems.push(`invalid end time "${endRaw}"`);
    const brk = /^\d+$/.test(breakRaw) ? Number(breakRaw) : null;
    if (brk === null || !Number.isSafeInteger(brk)) {
      problems.push(`invalid break_minutes "${breakRaw}"`);
    }
    if (problems.length) {
      fail(problems.join('; '));
      continue;
    }

    if (end <= start) {
      fail(`end ${endRaw} is not after start ${startRaw}`);
      continue;
    }
    if (brk > end - start) {
      fail(`break of ${brk} min exceeds shift length of ${end - start} min`);
      continue;
    }
    shifts.push({ line, employee, date, start, end, paid: end - start - brk });
  }

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(s);
  }
  for (const group of byDay.values()) {
    group.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < group.length; i++) {
      if (group[i].start < group[i - 1].end) {
        errors.push(
          `line ${group[i].line}: shift overlaps the shift on line ${group[i - 1].line} ` +
            `(${group[i].employee}, ${group[i].date})`,
        );
      }
    }
  }
  return { shifts, errors };
}

function compute(shifts) {
  // Total paid minutes per employee per day.
  const perDay = new Map();
  for (const s of shifts) {
    let days = perDay.get(s.employee);
    if (!days) perDay.set(s.employee, (days = new Map()));
    days.set(s.date, (days.get(s.date) ?? 0) + s.paid);
  }
  const totals = [];
  for (const [employee, days] of perDay) {
    let regular = 0;
    let overtime = 0;
    for (const minutes of days.values()) {
      regular += Math.min(minutes, REGULAR_LIMIT);
      overtime += Math.max(minutes - REGULAR_LIMIT, 0);
    }
    totals.push([employee, { regular, overtime }]);
  }
  // Plain code-unit order, deterministic regardless of locale.
  totals.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return totals;
}

/** Serialised by hand: a plain object would reorder integer-like names such as "10". */
function format(totals) {
  const body = totals
    .map(([name, t]) => `${JSON.stringify(name)}: ${JSON.stringify(t).replace(/([:,])/g, '$1 ')}`)
    .join(', ');
  return `{${body}}`;
}

function main(argv) {
  if (argv.length !== 1) {
    throw new InputError('usage: node hours.mjs <shifts.csv>');
  }
  let text;
  try {
    text = readFileSync(argv[0], 'utf8');
  } catch (err) {
    throw new InputError(`cannot read ${argv[0]}: ${err.code ?? err.message}`);
  }
  const { shifts, errors } = parseShifts(text);
  if (errors.length) {
    throw new InputError(`${errors.length} invalid row(s):\n  ${errors.join('\n  ')}`);
  }
  process.stdout.write(format(compute(shifts)) + '\n');
}

try {
  main(process.argv.slice(2));
} catch (err) {
  if (!(err instanceof InputError)) throw err;
  process.stderr.write(`error: ${err.message}\n`);
  process.exitCode = 1;
}
