#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const REQUIRED_COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Parses CSV text (RFC 4180 quoting, CRLF/LF/CR line endings) into rows of fields. */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  let line = 1;
  let rowLine = 1;

  const endRow = () => {
    row.push(field);
    field = '';
    rows.push({ line: rowLine, fields: row });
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
    } else if (c === '"') {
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
  if (inQuotes) throw new Error(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || row.length > 0) endRow();

  // Skip blank lines (including lines of only commas/whitespace).
  return rows.filter((r) => r.fields.some((f) => f.trim() !== ''));
}

/** Returns minutes since midnight for "H:MM"/"HH:MM" (00:00-23:59), or null. */
function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h <= 23 && min <= 59 ? h * 60 + min : null;
}

/** Validates an ISO calendar date (YYYY-MM-DD) and returns it, or null. */
function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  const valid =
    dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
  return valid ? s : null;
}

/** Parses the CSV into validated shifts. Throws with all problems listed. */
function loadShifts(text) {
  const rows = parseCsv(text.replace(/^﻿/, ''));
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].fields.map((h) => h.trim().toLowerCase());
  const index = {};
  for (const col of REQUIRED_COLUMNS) {
    const i = header.indexOf(col);
    if (i === -1) throw new Error(`missing required column "${col}"`);
    index[col] = i;
  }

  const errors = [];
  const shifts = [];

  for (const { line, fields } of rows.slice(1)) {
    const get = (col) => (fields[index[col]] ?? '').trim();
    const problems = [];

    const employee = get('employee').replace(/\s+/g, ' ');
    if (!employee) problems.push('employee is empty');

    const date = parseDate(get('date'));
    if (!date) problems.push(`invalid date "${get('date')}"`);

    const start = parseTime(get('start'));
    if (start === null) problems.push(`invalid start time "${get('start')}"`);

    const end = parseTime(get('end'));
    if (end === null) problems.push(`invalid end time "${get('end')}"`);

    const breakRaw = get('break_minutes');
    const breakMinutes = /^\d+$/.test(breakRaw) ? Number(breakRaw) : null;
    if (breakMinutes === null) problems.push(`invalid break_minutes "${breakRaw}"`);

    if (start !== null && end !== null) {
      if (end <= start) {
        problems.push('end must be after start');
      } else if (breakMinutes !== null && breakMinutes > end - start) {
        problems.push('break is longer than the shift');
      }
    }

    if (problems.length > 0) {
      errors.push(`line ${line}: ${problems.join('; ')}`);
    } else {
      shifts.push({ line, employee, date, start, end, paid: end - start - breakMinutes });
    }
  }

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(s);
  }
  for (const group of byDay.values()) {
    group.sort((a, b) => a.start - b.start);
    for (let i = 1; i < group.length; i++) {
      if (group[i].start < group[i - 1].end) {
        errors.push(
          `line ${group[i].line}: shift overlaps the shift on line ${group[i - 1].line}`,
        );
      }
    }
  }

  if (errors.length > 0) {
    errors.sort((a, b) => parseInt(a.slice(5), 10) - parseInt(b.slice(5), 10));
    throw new Error(`invalid input:\n  ${errors.join('\n  ')}`);
  }
  return shifts;
}

/** Sums paid minutes per employee-day, then splits into regular and overtime. */
function computeTotals(shifts) {
  const days = new Map(); // employee -> Map(date -> paid minutes)
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const perDay = days.get(s.employee);
    perDay.set(s.date, (perDay.get(s.date) ?? 0) + s.paid);
  }

  const totals = [];
  for (const [employee, perDay] of days) {
    let regular = 0;
    let overtime = 0;
    for (const paid of perDay.values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.push({ employee, regular, overtime });
  }
  // Plain code-unit order, independent of locale.
  totals.sort((a, b) => (a.employee < b.employee ? -1 : a.employee > b.employee ? 1 : 0));
  return totals;
}

/** Serialises by hand: plain objects would reorder integer-like employee names. */
function formatOutput(totals) {
  const entries = totals.map(
    (t) =>
      `${JSON.stringify(t.employee)}: {"regular": ${t.regular}, "overtime": ${t.overtime}}`,
  );
  return `{${entries.join(', ')}}`;
}

function main(argv) {
  if (argv.length !== 1) {
    console.error('usage: node hours.mjs <shifts.csv>');
    return 2;
  }
  try {
    const text = readFileSync(argv[0], 'utf8');
    process.stdout.write(formatOutput(computeTotals(loadShifts(text)))+ '\n');
    return 0;
  } catch (err) {
    const msg = err.code === 'ENOENT' ? `file not found: ${argv[0]}` : err.message;
    console.error(`error: ${msg}`);
    return 1;
  }
}

process.exitCode = main(process.argv.slice(2));
