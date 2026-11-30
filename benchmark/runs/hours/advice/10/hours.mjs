#!/usr/bin/env node
// Computes regular/overtime paid minutes per employee from a shifts CSV.
// Usage: node hours.mjs shifts.csv
import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

/** Minimal RFC 4180 parser (quoted fields, escaped quotes, CRLF/LF/CR). */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  let line = 1;
  let rowLine = 1;
  let fieldWasQuoted = false;

  const endField = () => {
    row.push(fieldWasQuoted ? field : field.trim());
    field = '';
    fieldWasQuoted = false;
  };
  const endRow = () => {
    endField();
    rows.push({ line: rowLine, cells: row });
    row = [];
    rowLine = line;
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
      fieldWasQuoted = true;
      field = '';
    } else if (c === ',') {
      endField();
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      line++;
      endRow();
    } else {
      field += c;
    }
  }
  if (inQuotes) throw new Error(`line ${rowLine}: unterminated quoted field`);
  if (field !== '' || row.length > 0 || fieldWasQuoted) endRow();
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

function parseShift({ line, cells }, index) {
  const get = (name) => (cells[index[name]] ?? '').trim();
  const fail = (msg) => { throw new Error(`line ${line}: ${msg}`); };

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
  // An empty break cell is treated as "no break"; anything else must be a whole number.
  if (rawBreak !== '' && !/^\d+$/.test(rawBreak)) fail(`invalid break_minutes "${rawBreak}"`);
  const breakMin = rawBreak === '' ? 0 : Number(rawBreak);

  const paid = end - start - breakMin;
  if (paid < 0) fail(`break of ${breakMin} min exceeds shift length of ${end - start} min`);

  return { line, employee, date, start, end, paid };
}

function compute(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);

  const rows = parseCsv(text).filter((r) => r.cells.some((c) => c !== ''));
  if (rows.length === 0) throw new Error('file is empty');

  const header = rows[0].cells.map((h) => h.toLowerCase());
  const index = {};
  for (const col of COLUMNS) {
    index[col] = header.indexOf(col);
    if (index[col] === -1) throw new Error(`line ${rows[0].line}: missing column "${col}"`);
  }

  const errors = [];
  const shifts = [];
  for (const row of rows.slice(1)) {
    try {
      shifts.push(parseShift(row, index));
    } catch (e) {
      errors.push(e.message);
    }
  }

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(s);
  }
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
  }

  if (errors.length > 0) {
    const err = new Error(errors.join('\n'));
    err.multiple = errors.length;
    throw err;
  }

  const dayTotals = new Map();
  for (const [key, day] of byDay) {
    const [employee] = JSON.parse(key);
    const paid = day.reduce((sum, s) => sum + s.paid, 0);
    const t = dayTotals.get(employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, REGULAR_LIMIT);
    t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    dayTotals.set(employee, t);
  }

  const result = {};
  for (const name of [...dayTotals.keys()].sort()) result[name] = dayTotals.get(name);
  return result;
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
  } catch (e) {
    console.error(`error: cannot read ${args[0]}: ${e.message}`);
    process.exit(1);
  }

  try {
    process.stdout.write(JSON.stringify(compute(text)) + '\n');
  } catch (e) {
    console.error(`error: ${args[0]} has problems, no output produced:\n${e.message}`);
    process.exit(1);
  }
}

main();
