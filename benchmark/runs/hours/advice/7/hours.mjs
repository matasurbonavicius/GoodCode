#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

/** RFC 4180-style CSV parser (quoted fields, escaped quotes, CRLF/LF/CR). */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let quoted = false;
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
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else {
        if (c === '\n') line++;
        field += c;
      }
    } else if (c === '"' && field === '') {
      quoted = true;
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
  if (quoted) throw new InputError(`line ${rowLine}: unterminated quoted field`);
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

function parseRow({ cells }) {
  if (cells.length !== COLUMNS.length) {
    throw new Error(`expected ${COLUMNS.length} columns, found ${cells.length}`);
  }
  const [name, dateRaw, startRaw, endRaw, breakRaw] = cells.map((c) => c.trim());
  const employee = name.replace(/\s+/g, ' ');
  if (!employee) throw new Error('missing employee');
  const date = parseDate(dateRaw);
  if (!date) throw new Error(`invalid date "${dateRaw}"`);
  const start = parseTime(startRaw);
  if (start === null) throw new Error(`invalid start time "${startRaw}"`);
  const end = parseTime(endRaw);
  if (end === null) throw new Error(`invalid end time "${endRaw}"`);
  if (end <= start) throw new Error(`end ${endRaw} is not after start ${startRaw}`);
  if (!/^\d+$/.test(breakRaw)) throw new Error(`invalid break_minutes "${breakRaw}"`);
  const breakMinutes = Number(breakRaw);
  const paid = end - start - breakMinutes;
  if (paid < 0) throw new Error(`break of ${breakMinutes} min exceeds shift length`);
  return { employee, date, start, end, paid };
}

function compute(text) {
  const rows = parseCsv(text.replace(/^﻿/, ''))
    // Ignore blank lines (including lines of only commas/whitespace).
    .filter(({ cells }) => cells.some((c) => c.trim() !== ''));
  if (rows.length === 0) throw new InputError('file is empty');

  const header = rows[0].cells.map((c) => c.trim().toLowerCase());
  if (header.length !== COLUMNS.length || COLUMNS.some((c, i) => header[i] !== c)) {
    throw new InputError(`line ${rows[0].line}: header must be ${COLUMNS.join(',')}`);
  }

  const errors = [];
  const people = new Map(); // lowercase name -> { name, days: Map<date, {paid, shifts}> }
  for (const row of rows.slice(1)) {
    let s;
    try {
      s = parseRow(row);
    } catch (e) {
      errors.push(`line ${row.line}: ${e.message}`);
      continue;
    }
    const key = s.employee.toLowerCase();
    if (!people.has(key)) people.set(key, { name: s.employee, days: new Map() });
    const days = people.get(key).days;
    if (!days.has(s.date)) days.set(s.date, { paid: 0, shifts: [] });
    const day = days.get(s.date);
    const clash = day.shifts.find((o) => s.start < o.end && o.start < s.end);
    if (clash) {
      errors.push(`line ${row.line}: shift overlaps or duplicates line ${clash.line} for ${s.employee} on ${s.date}`);
      continue;
    }
    day.shifts.push({ start: s.start, end: s.end, line: row.line });
    day.paid += s.paid;
  }
  if (errors.length) throw new InputError(errors.join('\n'));

  const totals = [];
  for (const { name, days } of people.values()) {
    let regular = 0;
    let overtime = 0;
    for (const { paid } of days.values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.push([name, { regular, overtime }]);
  }
  totals.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return Object.fromEntries(totals);
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    return 2;
  }
  try {
    let text;
    try {
      text = readFileSync(args[0], 'utf8');
    } catch (e) {
      throw new InputError(`cannot read ${args[0]}: ${e.code ?? e.message}`);
    }
    console.log(JSON.stringify(compute(text)));
    return 0;
  } catch (e) {
    if (!(e instanceof InputError)) throw e;
    console.error(`error: ${e.message}`);
    return 1;
  }
}

process.exitCode = main();
