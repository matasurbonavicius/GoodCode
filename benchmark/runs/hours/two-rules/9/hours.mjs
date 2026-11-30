import { readFileSync } from 'node:fs';

const REGULAR_LIMIT = 480;
const HEADER = ['employee', 'date', 'start', 'end', 'break_minutes'];

class ParseError extends Error {}

// Minimal RFC-4180 style splitter: returns array of {line, fields}.
function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const records = [];
  let fields = [], field = '', quoted = false, wasQuoted = false, line = 1, startLine = 1;
  const endRecord = () => {
    fields.push(field);
    records.push({ line: startLine, fields, blank: fields.length === 1 && fields[0] === '' && !wasQuoted });
    fields = []; field = ''; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === '\n') line++; field += c; }
    } else if (c === '"') {
      if (field !== '') throw new ParseError(`line ${line}: unexpected quote inside unquoted field`);
      quoted = true; wasQuoted = true;
    } else if (c === ',') {
      fields.push(field); field = '';
    } else if (c === '\r' || c === '\n') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRecord(); line++; startLine = line;
    } else field += c;
  }
  if (quoted) throw new ParseError(`line ${startLine}: unterminated quoted field`);
  if (field !== '' || fields.length > 0) endRecord();
  return records;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new Error(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new Error(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new Error(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) throw new Error(`${name} "${s}" is out of range`);
  return h * 60 + mi;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new Error(`break_minutes "${s}" is not a whole number of minutes`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new Error(`break_minutes "${s}" is too large`);
  return n;
}

function parseShift(fields) {
  const [rawEmp, rawDate, rawStart, rawEnd, rawBreak] = fields.map((f) => f.trim());
  if (rawEmp === '') throw new Error('employee is empty');
  const date = parseDate(rawDate);
  const start = parseTime(rawStart, 'start');
  const end = parseTime(rawEnd, 'end');
  if (end <= start) throw new Error(`end ${rawEnd} is not after start ${rawStart} (shifts must end on the same day)`);
  const brk = parseBreak(rawBreak);
  const paid = end - start - brk;
  if (paid < 0) throw new Error(`break of ${brk} min is longer than the shift (${end - start} min)`);
  return { employee: rawEmp, date, start, end, paid };
}

function parseShifts(text) {
  const records = parseCsv(text);
  if (records.length === 0) throw new ParseError('file is empty');
  const errors = [];
  const head = records[0].fields.map((f) => f.trim());
  if (head.length !== HEADER.length || head.some((h, i) => h !== HEADER[i]))
    throw new ParseError(`line 1: header must be "${HEADER.join(',')}"`);

  const shifts = [];
  for (const { line, fields, blank } of records.slice(1)) {
    if (blank) { errors.push(`line ${line}: blank line`); continue; }
    if (fields.length !== HEADER.length) {
      errors.push(`line ${line}: expected ${HEADER.length} columns, found ${fields.length}`);
      continue;
    }
    try { shifts.push({ line, ...parseShift(fields) }); }
    catch (e) { errors.push(`line ${line}: ${e.message}`); }
  }
  if (errors.length === 0 && shifts.length === 0) errors.push('file has no shifts');

  // Shifts of one employee on one day must not overlap.
  const byDay = new Map();
  for (const s of shifts) {
    const k = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(s);
  }
  for (const list of byDay.values()) {
    list.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < list.length; i++) {
      if (list[i].start < list[i - 1].end)
        errors.push(`line ${list[i].line}: shift overlaps the shift on line ${list[i - 1].line} (${list[i].employee}, ${list[i].date})`);
    }
  }
  if (errors.length) throw new ParseError(errors.join('\n'));
  return { shifts, byDay };
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) throw new ParseError('usage: node hours.mjs shifts.csv');
  let text;
  try { text = readFileSync(args[0], { encoding: 'utf8' }); }
  catch (e) { throw new ParseError(`cannot read ${args[0]}: ${e.message}`); }
  if (text.includes('�')) throw new ParseError('file is not valid UTF-8');

  const { byDay } = parseShifts(text);
  const totals = new Map();
  for (const [k, list] of byDay) {
    const [employee] = JSON.parse(k);
    const paid = list.reduce((a, s) => a + s.paid, 0);
    const t = totals.get(employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, REGULAR_LIMIT);
    t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    totals.set(employee, t);
  }
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const body = names
    .map((n) => `${JSON.stringify(n)}: {"regular": ${totals.get(n).regular}, "overtime": ${totals.get(n).overtime}}`)
    .join(', ');
  process.stdout.write(`{${body}}\n`);
}

try { main(); }
catch (e) {
  if (!(e instanceof ParseError)) throw e;
  process.stderr.write(`error: ${e.message}\n`);
  process.exit(1);
}
