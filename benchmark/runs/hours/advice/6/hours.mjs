#!/usr/bin/env node
// Usage: node hours.mjs shifts.csv
// Prints regular/overtime paid minutes per employee as JSON on stdout.
// Any invalid row is reported on stderr (with its line number) and the
// program exits with status 1 without printing totals, so payroll figures
// are never silently based on partial data.

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const REQUIRED = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR. */
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  let line = 1;
  let rowLine = 1;
  const endRow = () => {
    row.push(field);
    field = '';
    rows.push({ line: rowLine, cells: row });
    row = [];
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
    } else if (c === '"' && field === '') {
      inQuotes = true;
    } else if (c === ',') {
      row.push(field);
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
  if (inQuotes) throw new Error('unterminated quoted field at end of file');
  if (field !== '' || row.length > 0) endRow();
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

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h <= 23 && min <= 59 ? h * 60 + min : null;
}

/** Returns {shift} or {error} for one data row. */
function parseShift(rec) {
  const employee = rec.employee.trim().replace(/\s+/g, ' ');
  if (!employee) return { error: 'missing employee' };

  const date = parseDate(rec.date.trim());
  if (!date) return { error: `invalid date "${rec.date}" (expected YYYY-MM-DD)` };

  const start = parseTime(rec.start.trim());
  if (start === null) return { error: `invalid start time "${rec.start}" (expected HH:MM, 24-hour)` };
  const end = parseTime(rec.end.trim());
  if (end === null) return { error: `invalid end time "${rec.end}" (expected HH:MM, 24-hour)` };
  if (end <= start) return { error: `end ${rec.end.trim()} is not after start ${rec.start.trim()}` };

  const breakText = rec.break_minutes.trim();
  if (!/^\d+$/.test(breakText)) {
    return { error: `invalid break_minutes "${rec.break_minutes}" (expected a whole number)` };
  }
  const breakMinutes = Number(breakText);
  const paid = end - start - breakMinutes;
  if (paid < 0) return { error: `break of ${breakMinutes} min exceeds shift length of ${end - start} min` };

  return { shift: { employee, date, start, end, paid } };
}

function compute(text) {
  const errors = [];
  const rows = parseCsv(text).filter((r) => r.cells.some((c) => c.trim() !== ''));
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].cells.map((h) => h.trim().toLowerCase());
  const index = {};
  for (const name of REQUIRED) {
    const i = header.indexOf(name);
    if (i === -1) throw new Error(`missing required column "${name}"`);
    if (header.indexOf(name, i + 1) !== -1) throw new Error(`duplicate column "${name}"`);
    index[name] = i;
  }

  // employee -> date -> { paid, intervals }
  const byEmployee = new Map();
  for (const { line, cells } of rows.slice(1)) {
    if (cells.length !== header.length) {
      errors.push(`line ${line}: expected ${header.length} fields, found ${cells.length}`);
      continue;
    }
    const rec = {};
    for (const name of REQUIRED) rec[name] = cells[index[name]];
    const { shift, error } = parseShift(rec);
    if (error) {
      errors.push(`line ${line}: ${error}`);
      continue;
    }
    let days = byEmployee.get(shift.employee);
    if (!days) byEmployee.set(shift.employee, (days = new Map()));
    let day = days.get(shift.date);
    if (!day) days.set(shift.date, (day = { paid: 0, intervals: [] }));
    const clash = day.intervals.find((v) => shift.start < v.end && v.start < shift.end);
    if (clash) {
      errors.push(`line ${line}: shift overlaps the one from line ${clash.line} for ${shift.employee} on ${shift.date}`);
      continue;
    }
    day.intervals.push({ start: shift.start, end: shift.end, line });
    day.paid += shift.paid;
  }

  if (errors.length > 0) return { errors };

  const totals = [];
  for (const [employee, days] of byEmployee) {
    let regular = 0;
    let overtime = 0;
    for (const { paid } of days.values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.push([employee, regular, overtime]);
  }
  totals.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  return { totals };
}

function main(argv) {
  if (argv.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    return 2;
  }
  let text;
  try {
    text = readFileSync(argv[0], 'utf8');
  } catch (err) {
    console.error(`cannot read ${argv[0]}: ${err.message}`);
    return 2;
  }

  let result;
  try {
    result = compute(text);
  } catch (err) {
    console.error(`${argv[0]}: ${err.message}`);
    return 1;
  }
  if (result.errors) {
    console.error(`${argv[0]}: ${result.errors.length} invalid row(s), no output produced:`);
    for (const e of result.errors) console.error(`  ${e}`);
    return 1;
  }

  // Built by hand: a plain object would reorder numeric-looking names.
  const body = result.totals
    .map(([name, regular, overtime]) => `${JSON.stringify(name)}: {"regular": ${regular}, "overtime": ${overtime}}`)
    .join(', ');
  process.stdout.write(`{${body}}\n`);
  return 0;
}

process.exitCode = main(process.argv.slice(2));
