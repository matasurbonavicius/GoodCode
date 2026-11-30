import { readFileSync } from 'node:fs';

const HEADER = ['employee', 'date', 'start', 'end', 'break_minutes'];
const REGULAR_LIMIT = 480;

class ParseError extends Error {}

// ---- parsing: raw text -> typed shifts, or ParseError ----

function parseCsvLine(line, lineNo) {
  const fields = [];
  let i = 0;
  for (;;) {
    let value = '';
    if (line[i] === '"') {
      i++;
      for (;;) {
        if (i >= line.length) throw new ParseError(`line ${lineNo}: unterminated quote`);
        if (line[i] === '"') {
          if (line[i + 1] === '"') { value += '"'; i += 2; continue; }
          i++;
          break;
        }
        value += line[i++];
      }
      while (line[i] === ' ' || line[i] === '\t') i++;
      if (i < line.length && line[i] !== ',') throw new ParseError(`line ${lineNo}: text after closing quote`);
    } else {
      const next = line.indexOf(',', i);
      const end = next === -1 ? line.length : next;
      value = line.slice(i, end);
      if (value.includes('"')) throw new ParseError(`line ${lineNo}: stray quote in unquoted field`);
      i = end;
    }
    fields.push(value.trim());
    if (i >= line.length) break;
    i++; // skip comma
  }
  return fields;
}

function parseDate(s, lineNo) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new ParseError(`line ${lineNo}: date "${s}" is not YYYY-MM-DD`);
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
    throw new ParseError(`line ${lineNo}: date "${s}" does not exist`);
  }
  return s;
}

function parseTime(s, field, lineNo) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) throw new ParseError(`line ${lineNo}: ${field} "${s}" is not HH:MM`);
  const h = Number(m[1]), min = Number(m[2]);
  if (h > 23 || min > 59) throw new ParseError(`line ${lineNo}: ${field} "${s}" is not a valid 24-hour time`);
  return h * 60 + min;
}

function parseBreak(s, lineNo) {
  if (!/^\d+$/.test(s)) throw new ParseError(`line ${lineNo}: break_minutes "${s}" is not a whole number of minutes`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new ParseError(`line ${lineNo}: break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields, lineNo) {
  if (fields.length !== HEADER.length) {
    throw new ParseError(`line ${lineNo}: expected ${HEADER.length} columns, found ${fields.length}`);
  }
  const [employee, dateS, startS, endS, breakS] = fields;
  if (employee === '') throw new ParseError(`line ${lineNo}: employee is empty`);
  const date = parseDate(dateS, lineNo);
  const start = parseTime(startS, 'start', lineNo);
  const end = parseTime(endS, 'end', lineNo);
  if (end <= start) throw new ParseError(`line ${lineNo}: end ${endS} is not after start ${startS}`);
  const breakMinutes = parseBreak(breakS, lineNo);
  if (breakMinutes > end - start) {
    throw new ParseError(`line ${lineNo}: break of ${breakMinutes} min exceeds shift length of ${end - start} min`);
  }
  return { lineNo, employee, date, start, end, paid: end - start - breakMinutes };
}

function parseFile(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const lines = text.split(/\r\n|\n|\r/);
  if (lines.length && lines[lines.length - 1] === '') lines.pop();
  if (lines.length === 0) throw [new ParseError('file is empty')];

  const errors = [];
  let header;
  try {
    header = parseCsvLine(lines[0], 1).map((h) => h.toLowerCase());
  } catch (e) { throw [e]; }
  if (header.length !== HEADER.length || header.some((h, i) => h !== HEADER[i])) {
    throw [new ParseError(`line 1: header must be "${HEADER.join(',')}"`)];
  }

  const shifts = [];
  for (let i = 1; i < lines.length; i++) {
    const lineNo = i + 1;
    try {
      if (lines[i].trim() === '') throw new ParseError(`line ${lineNo}: blank line`);
      shifts.push(parseShift(parseCsvLine(lines[i], lineNo), lineNo));
    } catch (e) {
      if (!(e instanceof ParseError)) throw e;
      errors.push(e);
    }
  }
  if (errors.length === 0 && shifts.length === 0) errors.push(new ParseError('file has no shifts'));

  // cross-row check: shifts of one employee on one day must not overlap
  const groups = new Map();
  for (const s of shifts) {
    const key = JSON.stringify([s.employee, s.date]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(s);
  }
  for (const g of groups.values()) {
    g.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < g.length; i++) {
      if (g[i].start < g[i - 1].end) {
        errors.push(new ParseError(
          `line ${g[i].lineNo}: shift overlaps the shift on line ${g[i - 1].lineNo} (${g[i].employee}, ${g[i].date})`));
      }
    }
  }
  if (errors.length) {
    errors.sort((a, b) => Number(/\d+/.exec(a.message)?.[0] ?? 0) - Number(/\d+/.exec(b.message)?.[0] ?? 0));
    throw errors;
  }
  return shifts;
}

// ---- computation on typed values ----

function totals(shifts) {
  const perDay = new Map(); // employee -> Map(date -> paid)
  for (const s of shifts) {
    if (!perDay.has(s.employee)) perDay.set(s.employee, new Map());
    const days = perDay.get(s.employee);
    days.set(s.date, (days.get(s.date) ?? 0) + s.paid);
  }
  const result = new Map();
  for (const [employee, days] of perDay) {
    let regular = 0, overtime = 0;
    for (const paid of days.values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    result.set(employee, { regular, overtime });
  }
  return result;
}

function render(result) {
  // built by hand: plain objects would reorder numeric-like names and mishandle "__proto__"
  const names = [...result.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const items = names.map((n) => {
    const { regular, overtime } = result.get(n);
    return `${JSON.stringify(n)}: {"regular": ${regular}, "overtime": ${overtime}}`;
  });
  return `{${items.join(', ')}}`;
}

// ---- main ----

const args = process.argv.slice(2);
if (args.length !== 1) {
  console.error('usage: node hours.mjs shifts.csv');
  process.exit(2);
}
let text;
try {
  const buf = readFileSync(args[0]);
  text = new TextDecoder('utf-8', { fatal: true }).decode(buf);
} catch (e) {
  console.error(`error: cannot read ${args[0]}: ${e.message}`);
  process.exit(1);
}
try {
  console.log(render(totals(parseFile(text))));
} catch (e) {
  const errs = Array.isArray(e) ? e : [e];
  if (!errs.every((x) => x instanceof ParseError)) throw e;
  for (const x of errs) console.error(`error: ${x.message}`);
  process.exit(1);
}
