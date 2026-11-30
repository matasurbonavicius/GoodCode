import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[i + 1] === '"') field += text[i++];
      else quoted = false;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field);
      field = "";
      rows.push(row);
      row = [];
    } else field += c;
  }
  row.push(field);
  rows.push(row);
  return rows
    .map((r) => r.map((f) => f.trim()))
    .filter((r) => r.some((f) => f !== ""));
}

function parseTime(value) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], m[2] - 1, +m[3]));
  return d.toISOString().startsWith(value) ? value : null;
}

// Returns { employee, date, start, end, breakMinutes } or throws a reason.
function parseShift(record) {
  const employee = record.employee.replace(/\s+/g, " ");
  if (!employee) throw new Error("missing employee");
  const date = parseDate(record.date);
  if (!date) throw new Error(`bad date "${record.date}"`);
  const start = parseTime(record.start);
  const end = parseTime(record.end);
  if (start === null) throw new Error(`bad start "${record.start}"`);
  if (end === null) throw new Error(`bad end "${record.end}"`);
  if (end <= start) throw new Error("end is not after start");
  const breakText = record.break_minutes;
  const breakMinutes = breakText === "" ? 0 : Number(breakText);
  if (!Number.isInteger(breakMinutes) || breakMinutes < 0) {
    throw new Error(`bad break_minutes "${breakText}"`);
  }
  const paid = end - start - breakMinutes;
  if (paid < 0) throw new Error("break is longer than the shift");
  return { employee, date, paid };
}

function main() {
  const file = process.argv[2];
  if (!file) {
    console.error("usage: node hours.mjs shifts.csv");
    process.exit(2);
  }
  const text = readFileSync(file, "utf8").replace(/^﻿/, "");
  const [header, ...lines] = parseCsv(text);
  const names = (header ?? []).map((h) => h.toLowerCase());
  const index = COLUMNS.map((c) => names.indexOf(c));
  const missing = COLUMNS.filter((_, i) => index[i] < 0);
  if (missing.length) {
    console.error(`missing columns: ${missing.join(", ")}`);
    process.exit(1);
  }

  // employee -> date -> paid minutes that day
  const days = new Map();
  const seen = new Set();
  lines.forEach((cells, i) => {
    const lineNo = i + 2;
    try {
      const record = Object.fromEntries(COLUMNS.map((c, j) => [c, cells[index[j]] ?? ""]));
      const shift = parseShift(record);
      const key = JSON.stringify(record);
      if (seen.has(key)) throw new Error("duplicate of an earlier row");
      seen.add(key);
      const byDate = days.get(shift.employee) ?? new Map();
      byDate.set(shift.date, (byDate.get(shift.date) ?? 0) + shift.paid);
      days.set(shift.employee, byDate);
    } catch (err) {
      console.error(`row ${lineNo} skipped: ${err.message}`);
    }
  });

  const result = {};
  for (const employee of [...days.keys()].sort()) {
    let regular = 0;
    let overtime = 0;
    for (const paid of days.get(employee).values()) {
      regular += Math.min(paid, REGULAR_LIMIT);
      overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    result[employee] = { regular, overtime };
  }
  console.log(JSON.stringify(result));
}

main();
