#!/usr/bin/env node
// Usage: node hours.mjs shifts.csv
// Prints per-employee regular/overtime paid minutes as one JSON object.

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Parse CSV text (RFC 4180 quoting) into rows of {line, cells}. Blank lines are skipped. */
function parseCsv(text) {
  const rows = [];
  let cells = [];
  let cell = '';
  let quoted = false;
  let wasQuoted = false;
  let line = 1;
  let rowLine = 1;

  const endCell = () => {
    cells.push(wasQuoted ? cell : cell.trim());
    cell = '';
    wasQuoted = false;
  };
  const endRow = () => {
    endCell();
    if (!(cells.length === 1 && cells[0] === '')) rows.push({ line: rowLine, cells });
    cells = [];
  };

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false;
      } else {
        if (ch === '\n') line++;
        cell += ch;
      }
    } else if (ch === '"' && cell.trim() === '' && !wasQuoted) {
      cell = '';
      quoted = true;
      wasQuoted = true;
    } else if (ch === ',') {
      endCell();
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      endRow();
      line++;
      rowLine = line;
    } else {
      cell += ch;
    }
  }
  if (quoted) throw new Error(`line ${rowLine}: unterminated quoted field`);
  if (cell !== '' || cells.length > 0 || wasQuoted) endRow();
  return rows;
}

function parseDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return value;
}

function parseTime(value) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseBreak(value) {
  return /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : null;
}

/** Turn CSV text into validated shifts. Returns {shifts, errors}. */
function loadShifts(text) {
  const rows = parseCsv(text.replace(/^﻿/, ''));
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].cells.map((c) => c.toLowerCase());
  const index = COLUMNS.map((name) => header.indexOf(name));
  const missing = COLUMNS.filter((_, i) => index[i] === -1);
  if (missing.length) throw new Error(`line ${rows[0].line}: missing column(s): ${missing.join(', ')}`);

  const shifts = [];
  const errors = [];
  for (const { line, cells } of rows.slice(1)) {
    if (cells.length !== header.length) {
      errors.push(`line ${line}: expected ${header.length} fields, found ${cells.length}`);
      continue;
    }
    const [employee, dateRaw, startRaw, endRaw, breakRaw] = index.map((i) => cells[i]);
    const problems = [];
    if (!employee) problems.push('empty employee');
    const date = parseDate(dateRaw);
    if (date === null) problems.push(`invalid date "${dateRaw}"`);
    const start = parseTime(startRaw);
    if (start === null) problems.push(`invalid start "${startRaw}"`);
    const end = parseTime(endRaw);
    if (end === null) problems.push(`invalid end "${endRaw}"`);
    const brk = parseBreak(breakRaw);
    if (brk === null) problems.push(`invalid break_minutes "${breakRaw}"`);
    if (start !== null && end !== null) {
      if (end <= start) problems.push(`end ${endRaw} is not after start ${startRaw}`);
      else if (brk !== null && brk > end - start) problems.push(`break (${brk}) exceeds shift length (${end - start})`);
    }
    if (problems.length) {
      errors.push(`line ${line}: ${problems.join('; ')}`);
      continue;
    }
    shifts.push({ line, employee, date, start, end, paid: end - start - brk });
  }
  return { shifts, errors };
}

/** Reject overlapping shifts for the same employee and day. */
function findOverlaps(shifts) {
  const groups = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(s);
  }
  const errors = [];
  for (const group of groups.values()) {
    group.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < group.length; i++) {
      if (group[i].start < group[i - 1].end) {
        errors.push(
          `line ${group[i].line}: shift overlaps line ${group[i - 1].line} ` +
            `(${group[i].employee}, ${group[i].date})`,
        );
      }
    }
  }
  return errors;
}

function summarize(shifts) {
  const perDay = new Map(); // employee -> Map(date -> paid minutes)
  for (const { employee, date, paid } of shifts) {
    if (!perDay.has(employee)) perDay.set(employee, new Map());
    const days = perDay.get(employee);
    days.set(date, (days.get(date) ?? 0) + paid);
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
  totals.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return totals;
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
    console.error(`error: cannot read ${argv[0]}: ${err.message}`);
    return 1;
  }

  let result;
  try {
    result = loadShifts(text);
  } catch (err) {
    console.error(`error: ${argv[0]}: ${err.message}`);
    return 1;
  }
  const errors = [...result.errors, ...findOverlaps(result.shifts)];
  if (errors.length) {
    console.error(`error: ${argv[0]} has ${errors.length} problem(s); no output produced:`);
    for (const e of errors) console.error(`  ${e}`);
    return 1;
  }

  // Built by hand so odd employee names (e.g. "__proto__") remain plain keys.
  const body = summarize(result.shifts)
    .map(([name, t]) => `${JSON.stringify(name)}: ${JSON.stringify(t)}`)
    .join(', ');
  console.log(`{${body}}`);
  return 0;
}

process.exitCode = main(process.argv.slice(2));
