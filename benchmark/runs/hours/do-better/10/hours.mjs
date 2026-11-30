import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF or LF.
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[i + 1] === '"') field += text[++i];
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
  return valid ? `${y}-${mo}-${d}` : null;
}

// Returns { employee, date, minutes } or throws with the reason the row is unusable.
function parseShift(record) {
  const employee = record.employee;
  if (!employee) throw new Error("missing employee");
  const date = parseDate(record.date);
  if (!date) throw new Error(`bad date "${record.date}"`);
  const start = parseTime(record.start);
  if (start === null) throw new Error(`bad start "${record.start}"`);
  const end = parseTime(record.end);
  if (end === null) throw new Error(`bad end "${record.end}"`);
  if (end <= start) throw new Error("end is not after start");
  // An empty break cell means no break.
  const breakText = record.break_minutes === "" ? "0" : record.break_minutes;
  if (!/^\d+$/.test(breakText)) throw new Error(`bad break_minutes "${record.break_minutes}"`);
  const minutes = end - start - Number(breakText);
  if (minutes < 0) throw new Error("break is longer than the shift");
  return { employee, date, minutes };
}

function main(path) {
  if (!path) {
    console.error("usage: node hours.mjs shifts.csv");
    return 2;
  }
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  if (!header) {
    console.error("shifts file is empty");
    return 1;
  }
  const names = header.map((h) => h.trim().toLowerCase());
  const index = COLUMNS.map((c) => names.indexOf(c));
  const missing = COLUMNS.filter((_, i) => index[i] < 0);
  if (missing.length) {
    console.error(`missing column(s): ${missing.join(", ")}`);
    return 1;
  }

  // employee -> date -> paid minutes
  const perDay = new Map();
  rows.forEach((cells, i) => {
    const record = Object.fromEntries(COLUMNS.map((c, j) => [c, (cells[index[j]] ?? "").trim()]));
    try {
      const { employee, date, minutes } = parseShift(record);
      const days = perDay.get(employee) ?? new Map();
      days.set(date, (days.get(date) ?? 0) + minutes);
      perDay.set(employee, days);
    } catch (err) {
      console.error(`line ${i + 2}: skipped, ${err.message}`);
    }
  });

  const result = {};
  for (const employee of [...perDay.keys()].sort()) {
    const totals = { regular: 0, overtime: 0 };
    for (const minutes of perDay.get(employee).values()) {
      totals.regular += Math.min(minutes, REGULAR_LIMIT);
      totals.overtime += Math.max(minutes - REGULAR_LIMIT, 0);
    }
    result[employee] = totals;
  }
  console.log(JSON.stringify(result));
  return 0;
}

process.exitCode = main(process.argv[2]);
