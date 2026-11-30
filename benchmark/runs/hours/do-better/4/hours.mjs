import { readFileSync } from "node:fs";

const REGULAR_LIMIT = 480;

// Minimal RFC 4180 parser: quoted fields, escaped quotes, CRLF/LF/CR line endings.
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
  if (field !== "" || row.length) {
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

function parseDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.toISOString().slice(0, 10) === value ? value : null;
}

// Returns { employee, date, start, end, paid } or throws with the reason the row is unusable.
function parseShift(record) {
  const employee = (record.employee ?? "").trim();
  if (!employee) throw new Error("missing employee");
  const date = parseDate((record.date ?? "").trim());
  if (!date) throw new Error(`invalid date "${record.date}"`);
  const start = parseTime((record.start ?? "").trim());
  const end = parseTime((record.end ?? "").trim());
  if (start === null) throw new Error(`invalid start "${record.start}"`);
  if (end === null) throw new Error(`invalid end "${record.end}"`);
  if (end <= start) throw new Error("end is not after start");
  const breakText = (record.break_minutes ?? "").trim();
  const breakMinutes = breakText === "" ? 0 : Number(breakText);
  if (!Number.isInteger(breakMinutes) || breakMinutes < 0) {
    throw new Error(`invalid break_minutes "${record.break_minutes}"`);
  }
  const paid = end - start - breakMinutes;
  if (paid < 0) throw new Error("break is longer than the shift");
  return { employee, date, start, end, paid };
}

function main(path) {
  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...lines] = parseCsv(text);
  if (!header) throw new Error("file is empty");
  const columns = header.map((h) => h.trim().toLowerCase());
  for (const name of ["employee", "date", "start", "end", "break_minutes"]) {
    if (!columns.includes(name)) throw new Error(`missing column "${name}"`);
  }

  const days = new Map(); // "employee\tdate" -> { employee, paid }
  const seen = new Set();
  lines.forEach((fields, i) => {
    const lineNo = i + 2;
    const record = Object.fromEntries(columns.map((c, j) => [c, fields[j]]));
    try {
      const shift = parseShift(record);
      // Shifts never overlap, so an identical repeated row is a duplicate entry.
      const id = [shift.employee, shift.date, shift.start, shift.end].join("\t");
      if (seen.has(id)) throw new Error("duplicate shift");
      seen.add(id);
      const key = `${shift.employee}\t${shift.date}`;
      const day = days.get(key) ?? { employee: shift.employee, paid: 0 };
      day.paid += shift.paid;
      days.set(key, day);
    } catch (err) {
      console.error(`line ${lineNo}: skipped: ${err.message}`);
    }
  });

  const totals = new Map();
  for (const { employee, paid } of days.values()) {
    const t = totals.get(employee) ?? { regular: 0, overtime: 0 };
    t.regular += Math.min(paid, REGULAR_LIMIT);
    t.overtime += Math.max(paid - REGULAR_LIMIT, 0);
    totals.set(employee, t);
  }

  const sorted = [...totals.keys()].sort();
  const result = Object.fromEntries(sorted.map((name) => [name, totals.get(name)]));
  console.log(JSON.stringify(result));
}

if (process.argv.length !== 3) {
  console.error("usage: node hours.mjs shifts.csv");
  process.exit(2);
}
try {
  main(process.argv[2]);
} catch (err) {
  console.error(`error: ${err.message}`);
  process.exit(1);
}
