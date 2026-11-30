import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR line ends.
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
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows.filter((r) => r.some((f) => f.trim() !== ""));
}

function parseTime(value) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function isIsoDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return false;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.toISOString().startsWith(value);
}

// Returns { employee, date, minutes } or throws an Error describing the problem.
function parseShift(record) {
  const employee = record.employee;
  if (!employee) throw new Error("missing employee");
  if (!isIsoDate(record.date)) throw new Error(`invalid date "${record.date}"`);
  const start = parseTime(record.start);
  const end = parseTime(record.end);
  if (start === null) throw new Error(`invalid start "${record.start}"`);
  if (end === null) throw new Error(`invalid end "${record.end}"`);
  // A blank break cell means no break.
  const breakText = record.break_minutes || "0";
  if (!/^\d+$/.test(breakText)) {
    throw new Error(`invalid break_minutes "${record.break_minutes}"`);
  }
  const minutes = end - start - Number(breakText);
  if (end <= start) throw new Error("end is not after start");
  if (minutes < 0) throw new Error("break longer than shift");
  return { employee, date: record.date, minutes };
}

function main(path) {
  if (!path) {
    console.error("usage: node hours.mjs shifts.csv");
    process.exit(2);
  }
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  const names = header.map((h) => h.trim().toLowerCase());
  const index = COLUMNS.map((c) => names.indexOf(c));
  const missing = COLUMNS.filter((_, i) => index[i] < 0);
  if (missing.length) {
    console.error(`missing columns: ${missing.join(", ")}`);
    process.exit(1);
  }

  const dayTotals = new Map(); // employee -> Map(date -> paid minutes)
  const seen = new Set();
  rows.forEach((fields, i) => {
    const line = i + 2;
    const record = Object.fromEntries(
      COLUMNS.map((c, j) => [c, (fields[index[j]] ?? "").trim()]),
    );
    try {
      const key = COLUMNS.map((c) => record[c]).join(",");
      if (seen.has(key)) throw new Error("duplicate of an earlier row");
      const shift = parseShift(record);
      seen.add(key);
      const days = dayTotals.get(shift.employee) ?? new Map();
      days.set(shift.date, (days.get(shift.date) ?? 0) + shift.minutes);
      dayTotals.set(shift.employee, days);
    } catch (err) {
      console.error(`line ${line}: skipped, ${err.message}`);
    }
  });

  const result = {};
  for (const employee of [...dayTotals.keys()].sort()) {
    let regular = 0;
    let overtime = 0;
    for (const minutes of dayTotals.get(employee).values()) {
      regular += Math.min(minutes, REGULAR_LIMIT);
      overtime += Math.max(minutes - REGULAR_LIMIT, 0);
    }
    result[employee] = { regular, overtime };
  }
  console.log(JSON.stringify(result));
}

main(process.argv[2]);
