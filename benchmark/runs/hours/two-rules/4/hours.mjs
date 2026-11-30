import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const HEADER = ['employee', 'date', 'start', 'end', 'break_minutes'];

class ParseError extends Error {}

// Split one CSV line into fields; supports double-quoted fields.
function splitCsv(line) {
  const fields = [];
  let cur = '';
  let i = 0;
  while (true) {
    if (line[i] === '"') {
      i++;
      while (true) {
        if (i >= line.length) throw new ParseError('unterminated quote');
        if (line[i] === '"') {
          if (line[i + 1] === '"') { cur += '"'; i += 2; continue; }
          i++;
          break;
        }
        cur += line[i++];
      }
      if (i < line.length && line[i] !== ',') throw new ParseError('text after closing quote');
    } else {
      while (i < line.length && line[i] !== ',') cur += line[i++];
    }
    fields.push(cur);
    cur = '';
    if (i >= line.length) return fields;
    i++; // skip comma
  }
}

function parseEmployee(s) {
  const v = s.trim();
  if (v === '') throw new ParseError('employee is empty');
  return v;
}

function parseDate(s) {
  const v = s.trim();
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (!m) throw new ParseError(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
    throw new ParseError(`date "${s}" does not exist`);
  }
  return v;
}

function parseTime(s, name) {
  const v = s.trim();
  const m = /^(\d{2}):(\d{2})$/.exec(v);
  if (!m) throw new ParseError(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = Number(m[1]), mi = Number(m[2]);
  if (h > 23 || mi > 59) throw new ParseError(`${name} "${s}" is out of range`);
  return h * 60 + mi;
}

function parseBreak(s) {
  const v = s.trim();
  if (!/^\d+$/.test(v)) throw new ParseError(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(v);
  if (!Number.isSafeInteger(n)) throw new ParseError(`break_minutes "${s}" is too large`);
  return n;
}

function parseRow(fields) {
  if (fields.length !== HEADER.length) {
    throw new ParseError(`expected ${HEADER.length} columns, found ${fields.length}`);
  }
  const employee = parseEmployee(fields[0]);
  const date = parseDate(fields[1]);
  const start = parseTime(fields[2], 'start');
  const end = parseTime(fields[3], 'end');
  const brk = parseBreak(fields[4]);
  if (end <= start) throw new ParseError(`end ${fields[3].trim()} is not after start ${fields[2].trim()}`);
  if (brk > end - start) throw new ParseError(`break of ${brk} min exceeds shift length of ${end - start} min`);
  return { employee, date, start, end, paid: end - start - brk };
}

function parseShifts(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const lines = text.split(/\r\n|\n|\r/);
  while (lines.length && lines[lines.length - 1].trim() === '') lines.pop();
  if (lines.length === 0) throw new ParseError('file is empty');

  const errors = [];
  let header;
  try { header = splitCsv(lines[0]).map((h) => h.trim()); } catch (e) { header = []; }
  if (header.join(',') !== HEADER.join(',')) {
    throw new ParseError(`line 1: header must be "${HEADER.join(',')}"`);
  }
  if (lines.length === 1) throw new ParseError('file has a header but no shifts');

  const rows = [];
  for (let n = 1; n < lines.length; n++) {
    try {
      rows.push({ line: n + 1, ...parseRow(splitCsv(lines[n])) });
    } catch (e) {
      if (!(e instanceof ParseError)) throw e;
      errors.push(`line ${n + 1}: ${e.message}`);
    }
  }

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const r of rows) {
    const key = `${r.employee}\u0000${r.date}`;
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(r);
  }
  for (const group of byDay.values()) {
    group.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < group.length; i++) {
      if (group[i].start < group[i - 1].end) {
        errors.push(`line ${group[i].line}: shift overlaps the shift on line ${group[i - 1].line} (${group[i].employee}, ${group[i].date})`);
      }
    }
  }

  if (errors.length) {
    errors.sort((a, b) => Number(/\d+/.exec(a)[0]) - Number(/\d+/.exec(b)[0]));
    throw new ParseError(errors.join('\n'));
  }
  return { rows, byDay };
}

function compute({ byDay }) {
  const totals = new Map();
  for (const group of byDay.values()) {
    const paid = group.reduce((s, r) => s + r.paid, 0);
    const t = totals.get(group[0].employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, REGULAR_LIMIT);
    t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    totals.set(group[0].employee, t);
  }
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return Object.fromEntries(names.map((n) => [n, totals.get(n)]));
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) {
    console.error('usage: node hours.mjs shifts.csv');
    process.exit(2);
  }
  let text;
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(args[0]));
  } catch (e) {
    console.error(`error: cannot read ${args[0]}: ${e.message}`);
    process.exit(1);
  }
  try {
    process.stdout.write(JSON.stringify(compute(parseShifts(text))) + '\n');
  } catch (e) {
    if (!(e instanceof ParseError)) throw e;
    console.error(`error: ${args[0]}:\n${e.message}`);
    process.exit(1);
  }
}

main();
