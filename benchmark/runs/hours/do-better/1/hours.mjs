import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;

// Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF, embedded newlines.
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
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.toISOString().slice(0, 10) === s ? s : null;
}

// Returns { employee, date, paid } or throws an Error describing the problem.
function parseShift(rec) {
  const employee = (rec.employee ?? "").trim().replace(/\s+/g, " ").toLowerCase();
  if (!employee) throw new Error("missing employee");
  const date = parseDate((rec.date ?? "").trim());
  if (!date) throw new Error(`bad date "${rec.date}"`);
  const start = parseTime((rec.start ?? "").trim());
  const end = parseTime((rec.end ?? "").trim());
  if (start === null || end === null) throw new Error(`bad time "${rec.start}"-"${rec.end}"`);
  if (end < start) throw new Error("end before start");
  const rawBreak = (rec.break_minutes ?? "").trim();
  const brk = rawBreak === "" ? 0 : Number(rawBreak);
  if (!Number.isInteger(brk) || brk < 0) throw new Error(`bad break "${rec.break_minutes}"`);
  const paid = end - start - brk;
  if (paid < 0) throw new Error("break longer than shift");
  return { employee, date, paid };
}

function main(path) {
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  if (!header) throw new Error("empty file");
  const columns = header.map((h) => h.trim().toLowerCase());
  for (const name of ["employee", "date", "start", "end", "break_minutes"]) {
    if (!columns.includes(name)) throw new Error(`missing column "${name}"`);
  }

  const days = new Map(); // employee -> date -> paid minutes
  const seen = new Set();
  rows.forEach((fields, i) => {
    const line = i + 2;
    const rec = Object.fromEntries(columns.map((c, j) => [c, fields[j]]));
    try {
      const { employee, date, paid } = parseShift(rec);
      // Shifts never overlap, so an identical repeated row is a duplicate.
      const key = [employee, date, rec.start.trim(), rec.end.trim(), rec.break_minutes?.trim()].join("|");
      if (seen.has(key)) throw new Error("duplicate row");
      seen.add(key);
      const perDay = days.get(employee) ?? new Map();
      perDay.set(date, (perDay.get(date) ?? 0) + paid);
      days.set(employee, perDay);
    } catch (err) {
      console.error(`line ${line}: skipped (${err.message})`);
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

try {
  if (!process.argv[2]) throw new Error("usage: node hours.mjs shifts.csv");
  main(process.argv[2]);
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
