import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF line endings.
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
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
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  return rows.filter((r) => r.some((f) => f.trim() !== ""));
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.toISOString().slice(0, 10) === s ? s : null;
}

// Returns { employee, date, paid } or throws an Error describing the problem.
function parseShift(record) {
  const employee = record.employee.trim().replace(/\s+/g, " ");
  if (!employee) throw new Error("missing employee");
  const date = parseDate(record.date.trim());
  if (!date) throw new Error(`invalid date "${record.date}"`);
  const start = parseTime(record.start.trim());
  const end = parseTime(record.end.trim());
  if (start === null) throw new Error(`invalid start "${record.start}"`);
  if (end === null) throw new Error(`invalid end "${record.end}"`);
  if (end <= start) throw new Error("end is not after start");
  const breakText = record.break_minutes.trim();
  if (!/^\d+$/.test(breakText)) throw new Error(`invalid break "${record.break_minutes}"`);
  const paid = end - start - Number(breakText);
  if (paid < 0) throw new Error("break is longer than the shift");
  return { employee, date, paid };
}

function main() {
  const file = process.argv[2];
  if (!file) {
    console.error("usage: node hours.mjs shifts.csv");
    process.exit(2);
  }

  let text;
  try {
    text = readFileSync(file, "utf8");
  } catch (err) {
    console.error(`cannot read ${file}: ${err.message}`);
    process.exit(2);
  }

  const [header, ...rows] = parseCsv(text.replace(/^﻿/, ""));
  const names = (header ?? []).map((h) => h.trim().toLowerCase());
  const index = Object.fromEntries(COLUMNS.map((c) => [c, names.indexOf(c)]));
  const missing = COLUMNS.filter((c) => index[c] < 0);
  if (missing.length) {
    console.error(`missing column(s): ${missing.join(", ")}`);
    process.exit(2);
  }

  // employee -> date -> paid minutes
  const days = new Map();
  let skipped = 0;
  rows.forEach((fields, i) => {
    const record = Object.fromEntries(COLUMNS.map((c) => [c, fields[index[c]] ?? ""]));
    try {
      const { employee, date, paid } = parseShift(record);
      const byDate = days.get(employee) ?? new Map();
      byDate.set(date, (byDate.get(date) ?? 0) + paid);
      days.set(employee, byDate);
    } catch (err) {
      skipped++;
      console.error(`row ${i + 2} skipped: ${err.message}`);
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
  if (skipped) process.exitCode = 1;
}

main();
