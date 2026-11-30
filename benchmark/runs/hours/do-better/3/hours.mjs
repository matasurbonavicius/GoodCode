#!/usr/bin/env node
// Paid hours per employee, split into regular and overtime (per-day, 480 min).
import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal RFC 4180 parser: quoted fields, escaped quotes, LF/CRLF/CR line ends.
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
    } else if (c === '"') {
      quoted = true;
    } else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += c;
    }
  }
  if (field !== "" || row.length) rows.push([...row, field]);
  return rows.filter((r) => r.some((f) => f.trim() !== ""));
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const [y, mo, d] = m.slice(1).map(Number);
  const dt = new Date(Date.UTC(y, mo - 1, d));
  const valid = dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
  return valid ? `${m[1]}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}` : null;
}

// Returns { name, date, paid } or throws an Error describing the problem.
function parseShift(record) {
  const name = record.employee.trim().replace(/\s+/g, " ");
  if (!name) throw new Error("missing employee");
  const date = parseDate(record.date.trim());
  if (!date) throw new Error(`bad date "${record.date}"`);
  const start = parseTime(record.start.trim());
  if (start === null) throw new Error(`bad start "${record.start}"`);
  const end = parseTime(record.end.trim());
  if (end === null) throw new Error(`bad end "${record.end}"`);
  if (end < start) throw new Error("end before start");
  const breakText = record.break_minutes.trim();
  if (!/^\d*$/.test(breakText)) throw new Error(`bad break "${record.break_minutes}"`);
  const paid = end - start - Number(breakText); // empty break counts as 0
  if (paid < 0) throw new Error("break longer than shift");
  return { name, date, paid };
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
  if (!header) {
    console.error("empty file");
    process.exit(2);
  }
  const index = Object.fromEntries(header.map((h, i) => [h.trim().toLowerCase(), i]));
  const missing = COLUMNS.filter((c) => !(c in index));
  if (missing.length) {
    console.error(`missing columns: ${missing.join(", ")}`);
    process.exit(2);
  }

  // Employees are matched case-insensitively; the first spelling seen is used.
  const employees = new Map(); // key -> { name, days: Map<date, minutes> }
  let skipped = 0;
  rows.forEach((fields, i) => {
    const record = Object.fromEntries(COLUMNS.map((c) => [c, fields[index[c]] ?? ""]));
    try {
      const { name, date, paid } = parseShift(record);
      const key = name.toLowerCase();
      if (!employees.has(key)) employees.set(key, { name, days: new Map() });
      const { days } = employees.get(key);
      days.set(date, (days.get(date) ?? 0) + paid);
    } catch (err) {
      skipped++;
      console.error(`line ${i + 2}: skipped, ${err.message}`);
    }
  });

  const result = {};
  const sorted = [...employees.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  for (const { name, days } of sorted) {
    let regular = 0;
    let overtime = 0;
    for (const minutes of days.values()) {
      regular += Math.min(minutes, REGULAR_LIMIT);
      overtime += Math.max(minutes - REGULAR_LIMIT, 0);
    }
    result[name] = { regular, overtime };
  }
  console.log(JSON.stringify(result));
  if (skipped) process.exitCode = 1;
}

main();
