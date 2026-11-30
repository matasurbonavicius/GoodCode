#!/usr/bin/env node
// Usage: node hours.mjs shifts.csv
// Prints per-employee regular/overtime paid minutes as JSON.
// Any invalid row aborts the run (exit 1) with every problem listed on stderr,
// because silently skipping rows would produce wrong payroll figures.

import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const REQUIRED = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR. Returns [{line, cells}]. */
function parseCsv(text) {
  const rows = [];
  let cells = [];
  let field = '';
  let inQuotes = false;
  let wasQuoted = false;
  let line = 1;
  let rowLine = 1;

  const endField = () => {
    cells.push(wasQuoted ? field : field.trim());
    field = '';
    wasQuoted = false;
  };
  const endRow = () => {
    endField();
    if (cells.some((c) => c !== '')) rows.push({ line: rowLine, cells });
    cells = [];
  };

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; }
        else inQuotes = false;
      } else {
        if (ch === '\n') line++;
        field += ch;
      }
    } else if (ch === '"' && field.trim() === '') {
      inQuotes = true;
      wasQuoted = true;
      field = '';
    } else if (ch === ',') {
      endField();
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      endRow();
      line++;
      rowLine = line;
    } else {
      field += ch;
    }
  }
  if (inQuotes) throw new Error(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || cells.length > 0) endRow();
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
  const [h, min] = [Number(m[1]), Number(m[2])];
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

function parseRow({ line, cells }, index) {
  const get = (name) => cells[index[name]] ?? '';
  const errors = [];
  const fail = (msg) => errors.push(`line ${line}: ${msg}`);

  if (cells.length > Object.keys(index).length) fail(`unexpected extra columns (${cells.length})`);

  const employee = get('employee');
  if (!employee) fail('missing employee');

  const date = parseDate(get('date'));
  if (!date) fail(`invalid date "${get('date')}" (expected YYYY-MM-DD)`);

  const start = parseTime(get('start'));
  if (start === null) fail(`invalid start time "${get('start')}" (expected HH:MM)`);

  const end = parseTime(get('end'));
  if (end === null) fail(`invalid end time "${get('end')}" (expected HH:MM)`);

  const rawBreak = get('break_minutes');
  const brk = /^\d+$/.test(rawBreak) ? Number(rawBreak) : null;
  if (brk === null || !Number.isSafeInteger(brk)) fail(`invalid break_minutes "${rawBreak}" (expected whole number)`);

  if (errors.length) return { errors };

  if (end <= start) return { errors: [`line ${line}: end ${get('end')} is not after start ${get('start')}`] };
  const paid = end - start - brk;
  if (paid < 0) return { errors: [`line ${line}: break of ${brk} min exceeds shift length of ${end - start} min`] };

  return { shift: { line, employee, date, start, end, paid } };
}

function compute(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = parseCsv(text);
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].cells.map((c) => c.toLowerCase());
  const index = {};
  for (const name of REQUIRED) {
    const i = header.indexOf(name);
    if (i === -1) throw new Error(`missing required column "${name}"`);
    index[name] = i;
  }

  const errors = [];
  const shifts = [];
  for (const row of rows.slice(1)) {
    const r = parseRow(row, index);
    if (r.errors) errors.push(...r.errors);
    else shifts.push(r.shift);
  }

  // Group by employee + day; shifts on a day must not overlap.
  const days = new Map(); // employee -> date -> shifts[]
  for (const s of shifts) {
    if (!days.has(s.employee)) days.set(s.employee, new Map());
    const byDate = days.get(s.employee);
    if (!byDate.has(s.date)) byDate.set(s.date, []);
    byDate.get(s.date).push(s);
  }

  const totals = {};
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
    totals[employee] = t;
  }

  if (errors.length) throw new Error(`${errors.length} problem(s) in input:\n  ${errors.join('\n  ')}`);

  const sorted = {};
  for (const name of Object.keys(totals).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))) {
    sorted[name] = totals[name];
  }
  return sorted;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    process.exit(2);
  }
  let text;
  try {
    text = readFileSync(args[0], 'utf8');
  } catch (err) {
    console.error(`error: cannot read ${args[0]}: ${err.message}`);
    process.exit(1);
  }
  try {
    process.stdout.write(JSON.stringify(compute(text)) + '\n');
  } catch (err) {
    console.error(`error: ${err.message}`);
    process.exit(1);
  }
}

main();
