import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal CSV parser: handles quoted fields, escaped quotes, CRLF and blank lines.
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  const endRow = () => {
    row.push(field);
    field = "";
    if (row.some((f) => f.trim() !== "")) rows.push(row);
    row = [];
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[i + 1] === '"') field += text[i++];
      else quoted = false;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n") endRow();
    else if (c !== "\r") field += c;
  }
  endRow();
  return rows;
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m || +m[1] > 23 || +m[2] > 59) throw new Error(`bad time "${s}"`);
  return +m[1] * 60 + +m[2];
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  const d = m && new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (!d || d.toISOString().slice(0, 10) !== s) throw new Error(`bad date "${s}"`);
  return s;
}

function paidMinutes(record) {
  const start = parseTime(record.start);
  const end = parseTime(record.end);
  if (!/^\d+$/.test(record.break_minutes)) throw new Error(`bad break "${record.break_minutes}"`);
  const paid = end - start - Number(record.break_minutes);
  if (end <= start) throw new Error("end is not after start");
  if (paid < 0) throw new Error("break longer than shift");
  return paid;
}

function main(path) {
  if (!path) {
    console.error("usage: node hours.mjs shifts.csv");
    return 2;
  }
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  const names = header?.map((h) => h.trim().toLowerCase()) ?? [];
  const index = Object.fromEntries(COLUMNS.map((c) => [c, names.indexOf(c)]));
  const missing = COLUMNS.filter((c) => index[c] < 0);
  if (missing.length) {
    console.error(`missing column(s): ${missing.join(", ")}`);
    return 1;
  }

  // employee key (case-insensitive) -> { name, days: Map<date, paid minutes> }
  const employees = new Map();
  let skipped = 0;
  rows.forEach((fields, i) => {
    const record = Object.fromEntries(COLUMNS.map((c) => [c, (fields[index[c]] ?? "").trim()]));
    try {
      const name = record.employee.replace(/\s+/g, " ");
      if (!name) throw new Error("missing employee");
      const date = parseDate(record.date);
      const paid = paidMinutes(record);
      const key = name.toLowerCase();
      if (!employees.has(key)) employees.set(key, { name, days: new Map() });
      const { days } = employees.get(key);
      days.set(date, (days.get(date) ?? 0) + paid);
    } catch (err) {
      skipped++;
      console.error(`row ${i + 2} skipped: ${err.message}`);
    }
  });

  const result = {};
  const sorted = [...employees.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  for (const { name, days } of sorted) {
    const totals = { regular: 0, overtime: 0 };
    for (const paid of days.values()) {
      totals.regular += Math.min(paid, REGULAR_LIMIT);
      totals.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    result[name] = totals;
  }
  console.log(JSON.stringify(result));
  return skipped ? 1 : 0;
}

try {
  process.exitCode = main(process.argv[2]);
} catch (err) {
  console.error(err.message);
  process.exitCode = 1;
}
