#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR. */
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
        if (text[i + 1] === '"') { field += '"'; i++; } else inQuotes = false;
      } else {
        if (c === '\n') line++;
        field += c;
      }
    } else if (c === '"' && field.trim() === '') {
      field = '';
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
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return s;
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

function parseRow(fields) {
  const [employee, dateRaw, startRaw, endRaw, breakRaw] = fields.map((f) => f.trim());
  if (employee === '') throw new Error('missing employee');
  const date = parseDate(dateRaw);
  if (!date) throw new Error(`invalid date "${dateRaw}"`);
  const start = parseTime(startRaw);
  if (start === null) throw new Error(`invalid start time "${startRaw}"`);
  const end = parseTime(endRaw);
  if (end === null) throw new Error(`invalid end time "${endRaw}"`);
  if (!/^\d+$/.test(breakRaw)) throw new Error(`invalid break_minutes "${breakRaw}"`);
  const brk = Number(breakRaw);
  if (end <= start) throw new Error(`end ${endRaw} is not after start ${startRaw}`);
  if (brk > end - start) throw new Error(`break of ${brk} min exceeds shift length of ${end - start} min`);
  return { employee, date, start, end, paid: end - start - brk };
}

function load(path) {
  const text = readFileSync(path, 'utf8').replace(/^﻿/, '');
  const rows = parseCsv(text).filter((r) => r.fields.some((f) => f.trim() !== ''));
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].fields.map((f) => f.trim().toLowerCase());
  const index = COLUMNS.map((name) => header.indexOf(name));
  const missing = COLUMNS.filter((_, i) => index[i] === -1);
  if (missing.length) throw new Error(`header is missing column(s): ${missing.join(', ')}`);

  const shifts = [];
  const errors = [];
  for (const { line, fields } of rows.slice(1)) {
    if (fields.length !== header.length) {
      errors.push(`line ${line}: expected ${header.length} fields, found ${fields.length}`);
      continue;
    }
    try {
      shifts.push({ line, ...parseRow(index.map((i) => fields[i])) });
    } catch (err) {
      errors.push(`line ${line}: ${err.message}`);
    }
  }
  return { shifts, errors };
}

function summarize(shifts) {
  const days = new Map(); // employee -> date -> shifts
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const byDate = days.get(s.employee);
    if (!byDate.has(s.date)) byDate.set(s.date, []);
    byDate.get(s.date).push(s);
  }

  const errors = [];
  const totals = new Map();
  for (const [employee, byDate] of days) {
    const t = { regular: 0, overtime: 0 };
    for (const [date, list] of byDate) {
      list.sort((a, b) => a.start - b.start);
      for (let i = 1; i < list.length; i++) {
        if (list[i].start < list[i - 1].end) {
          errors.push(`line ${list[i].line}: shift overlaps line ${list[i - 1].line} (${employee}, ${date})`);
        }
      }
      const paid = list.reduce((sum, s) => sum + s.paid, 0);
      t.regular += Math.min(paid, REGULAR_LIMIT);
      t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    totals.set(employee, t);
  }
  return { totals, errors };
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    process.exit(2);
  }

  let loaded;
  try {
    loaded = load(args[0]);
  } catch (err) {
    console.error(`error: ${args[0]}: ${err.code === 'ENOENT' ? 'file not found' : err.message}`);
    process.exit(1);
  }

  const { totals, errors: overlapErrors } = summarize(loaded.shifts);
  const errors = [...loaded.errors, ...overlapErrors];
  if (errors.length) {
    console.error(`error: ${errors.length} problem(s) in ${args[0]}; no output produced:`);
    for (const e of errors) console.error(`  ${e}`);
    process.exit(1);
  }

  // Built by hand so key order is exactly the sorted order (and safe for any name).
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const body = names
    .map((n) => `${JSON.stringify(n)}: ${JSON.stringify(totals.get(n))}`)
    .join(', ');
  process.stdout.write(`{${body}}\n`);
}

main();
