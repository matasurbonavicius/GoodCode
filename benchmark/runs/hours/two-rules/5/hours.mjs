import { readFileSync } from "node:fs";

const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];
const DAY_REGULAR = 480;

// Minimal RFC-4180 CSV reader: quoted fields, "" escapes, CRLF/LF. Returns [{line, fields}].
function readCsv(text) {
  const rows = [];
  let fields = [], field = "", quoted = false, wasQuoted = false, line = 1, start = 1;
  const endRow = () => {
    fields.push(field);
    if (!(fields.length === 1 && fields[0] === "" && !wasQuoted)) rows.push({ line: start, fields });
    fields = []; field = ""; wasQuoted = false;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else { if (c === "\n") line++; field += c; }
    } else if (c === '"' && field === "") { quoted = true; wasQuoted = true; }
    else if (c === '"') throw new Error(`line ${line}: stray quote inside unquoted field`);
    else if (c === ",") { fields.push(field); field = ""; wasQuoted = false; }
    else if (c === "\r" && text[i + 1] === "\n") continue;
    else if (c === "\n") { endRow(); line++; start = line; }
    else field += c;
  }
  if (quoted) throw new Error(`line ${start}: unterminated quoted field`);
  if (field !== "" || fields.length > 0) endRow();
  return rows;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) throw new Error(`date "${s}" is not ISO YYYY-MM-DD`);
  const [y, mo, d] = [+m[1], +m[2], +m[3]];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (y < 1 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
    throw new Error(`date "${s}" does not exist`);
  return s;
}

function parseTime(s, name) {
  const m = /^(\d{2}):(\d{2})$/.exec(s);
  if (!m) throw new Error(`${name} "${s}" is not a 24-hour HH:MM time`);
  const h = +m[1], mi = +m[2];
  if (h > 23 || mi > 59) throw new Error(`${name} "${s}" is out of range (00:00-23:59)`);
  return h * 60 + mi;
}

function parseBreak(s) {
  if (!/^\d+$/.test(s)) throw new Error(`break_minutes "${s}" is not a whole non-negative number`);
  const n = Number(s);
  if (!Number.isSafeInteger(n)) throw new Error(`break_minutes "${s}" is too large`);
  return n;
}

function parseRow({ line, fields }) {
  try {
    if (fields.length !== COLUMNS.length)
      throw new Error(`expected ${COLUMNS.length} fields, got ${fields.length}`);
    const [employee, date, st, en, br] = fields.map((f) => f.trim());
    if (employee === "") throw new Error("employee is empty");
    parseDate(date);
    const start = parseTime(st, "start");
    const end = parseTime(en, "end");
    if (end <= start) throw new Error(`end ${en} must be after start ${st} (shifts stay within one day)`);
    const brk = parseBreak(br);
    const paid = end - start - brk;
    if (brk > end - start) throw new Error(`break of ${brk} min exceeds shift length of ${end - start} min`);
    return { line, employee, date, start, end, paid };
  } catch (e) {
    throw new Error(`line ${line}: ${e.message}`);
  }
}

function compute(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const rows = readCsv(text);
  if (rows.length === 0) throw new Error("input is empty (no header row)");
  const header = rows[0].fields.map((f) => f.trim());
  if (header.length !== COLUMNS.length || header.some((h, i) => h !== COLUMNS[i]))
    throw new Error(`line ${rows[0].line}: header must be exactly "${COLUMNS.join(",")}"`);

  const errors = [];
  const shifts = [];
  for (const r of rows.slice(1)) {
    try { shifts.push(parseRow(r)); } catch (e) { errors.push(e.message); }
  }
  if (errors.length) throw new Error(errors.join("\n"));
  if (shifts.length === 0) throw new Error("no shifts in input");

  // Overlap check per employee and day.
  const byDay = new Map();
  for (const s of shifts) {
    const k = JSON.stringify([s.employee, s.date]);
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(s);
  }
  for (const list of byDay.values()) {
    list.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < list.length; i++)
      if (list[i].start < list[i - 1].end)
        errors.push(`line ${list[i].line}: shift overlaps the shift on line ${list[i - 1].line} (${list[i].employee}, ${list[i].date})`);
  }
  if (errors.length) throw new Error(errors.join("\n"));

  const totals = new Map();
  for (const list of byDay.values()) {
    const day = list.reduce((a, s) => a + s.paid, 0);
    const t = totals.get(list[0].employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(day, DAY_REGULAR);
    t.overtime += Math.max(day - DAY_REGULAR, 0);
    totals.set(list[0].employee, t);
  }
  return totals;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1) throw new Error("usage: node hours.mjs shifts.csv");
  let text;
  try { text = readFileSync(args[0], "utf8"); }
  catch (e) { throw new Error(`cannot read ${args[0]}: ${e.message}`); }
  if (text.includes("�")) throw new Error(`${args[0]} is not valid UTF-8`);
  const totals = compute(text);
  const names = [...totals.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  // Built by hand so integer-like names keep sorted order.
  const body = names.map((n) => `${JSON.stringify(n)}: ${JSON.stringify(totals.get(n))}`).join(", ");
  process.stdout.write(`{${body}}\n`);
}

try { main(); } catch (e) {
  process.stderr.write(`error: ${e.message}\n`);
  process.exit(1);
}
