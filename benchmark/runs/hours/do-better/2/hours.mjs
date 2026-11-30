import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

// Minimal RFC 4180 parser: quoted fields, escaped quotes, LF or CRLF.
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
      rows.push(row);
      row = [];
      field = "";
    } else field += c;
  }
  if (field !== "" || row.length) rows.push([...row, field]);
  return rows;
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m || +m[1] > 24 || +m[2] > 59) return null;
  const minutes = +m[1] * 60 + +m[2];
  return minutes <= 1440 ? minutes : null;
}

function parseDate(s) {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]) return null;
  return d.toISOString().slice(0, 10);
}

// Returns a normalized shift, or throws an Error describing what is wrong.
function parseShift(cells) {
  const [employee, date, start, end, brk] = cells.map((c) => c.trim());
  if (!employee) throw new Error("missing employee");
  const day = parseDate(date);
  if (!day) throw new Error(`bad date "${date}"`);
  const from = parseTime(start);
  if (from === null) throw new Error(`bad start "${start}"`);
  const to = parseTime(end);
  if (to === null) throw new Error(`bad end "${end}"`);
  if (to < from) throw new Error("end before start");
  if (brk !== "" && !/^\d+$/.test(brk)) throw new Error(`bad break_minutes "${brk}"`);
  const paid = to - from - Number(brk || 0);
  if (paid < 0) throw new Error("break longer than shift");
  return { employee, day, paid };
}

function main(path) {
  if (!path) {
    console.error("usage: node hours.mjs shifts.csv");
    return 2;
  }
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  const names = header?.map((h) => h.trim().toLowerCase());
  if (!names || COLUMNS.some((c, i) => names[i] !== c)) {
    console.error(`expected header: ${COLUMNS.join(",")}`);
    return 1;
  }

  // employee -> day -> paid minutes
  const perDay = new Map();
  const seen = new Set();
  rows.forEach((cells, i) => {
    if (cells.every((c) => c.trim() === "")) return;
    const line = i + 2;
    try {
      if (cells.length !== COLUMNS.length) throw new Error(`expected ${COLUMNS.length} columns, got ${cells.length}`);
      const shift = parseShift(cells);
      const key = cells.map((c) => c.trim()).join("\0");
      if (seen.has(key)) throw new Error("duplicate of an earlier row");
      seen.add(key);
      const days = perDay.get(shift.employee) ?? new Map();
      days.set(shift.day, (days.get(shift.day) ?? 0) + shift.paid);
      perDay.set(shift.employee, days);
    } catch (err) {
      console.error(`line ${line}: skipped, ${err.message}`);
    }
  });

  const result = {};
  for (const name of [...perDay.keys()].sort()) {
    const totals = { regular: 0, overtime: 0 };
    for (const paid of perDay.get(name).values()) {
      totals.regular += Math.min(paid, REGULAR_LIMIT);
      totals.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    }
    result[name] = totals;
  }
  console.log(JSON.stringify(result));
  return 0;
}

process.exitCode = main(process.argv[2]);
