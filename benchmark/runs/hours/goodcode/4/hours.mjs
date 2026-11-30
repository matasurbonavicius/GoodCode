// Paid hours per employee, split into regular and overtime minutes.
// Usage: node hours.mjs shifts.csv
import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  const path = process.argv[2];
  if (path === undefined) {
    fail(["usage: node hours.mjs shifts.csv"]);
  }

  const { shifts, errors } = parseShiftsCsv(readFileSync(path, "utf8"));
  errors.push(...findOverlaps(shifts));
  if (errors.length > 0) {
    fail(errors.map((error) => `${path}: ${error}`));
  }

  console.log(JSON.stringify(totalsByEmployee(shifts)));
}

function fail(messages) {
  console.error(messages.join("\n"));
  process.exit(1);
}

// ---- Logic: values in, values out ----

// Returns { employee: { regular, overtime } } in minutes, sorted by employee name.
function totalsByEmployee(shifts) {
  const paidByEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    paidByEmployeeDay.set(key, (paidByEmployeeDay.get(key) ?? 0) + shift.paidMinutes);
  }

  const totals = {};
  for (const [key, paid] of paidByEmployeeDay) {
    const [employee] = JSON.parse(key);
    const total = (totals[employee] ??= { regular: 0, overtime: 0 });
    total.regular += Math.min(paid, REGULAR_MINUTES_PER_DAY);
    total.overtime += Math.max(paid - REGULAR_MINUTES_PER_DAY, 0);
  }

  const sortedNames = Object.keys(totals).sort();
  return Object.fromEntries(sortedNames.map((name) => [name, totals[name]]));
}

// The brief says shifts of one day never overlap; the file is hand-edited, so
// an overlap (or a duplicated row) means a wrong total unless we refuse it.
function findOverlaps(shifts) {
  const errors = [];
  const byEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    byEmployeeDay.set(key, [...(byEmployeeDay.get(key) ?? []), shift]);
  }

  for (const sameDay of byEmployeeDay.values()) {
    const byStart = [...sameDay].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < byStart.length; i++) {
      const earlier = byStart[i - 1];
      const later = byStart[i];
      if (later.startMinute < earlier.endMinute) {
        errors.push(
          `line ${later.line}: shift of ${later.employee} on ${later.date} overlaps the shift on line ${earlier.line}`,
        );
      }
    }
  }
  return errors;
}

// ---- Door: CSV text becomes valid shifts, or a list of errors ----

// A shift is { employee, date, startMinute, endMinute, paidMinutes, line }.
function parseShiftsCsv(text) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const errors = [];
  const shifts = [];

  const header = lines[0].split(",").map((name) => name.trim());
  if (header.join(",") !== COLUMNS.join(",")) {
    return { shifts, errors: [`line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`] };
  }

  lines.forEach((text, index) => {
    const line = index + 1;
    if (line === 1 || text.trim() === "") return;
    const result = parseShiftRow(text, line);
    if (result.error) errors.push(result.error);
    else shifts.push(result.shift);
  });
  return { shifts, errors };
}

function parseShiftRow(text, line) {
  const cells = text.split(",").map((cell) => cell.trim());
  if (cells.length !== COLUMNS.length) {
    return { error: `line ${line}: expected ${COLUMNS.length} columns, got ${cells.length}: "${text}"` };
  }
  const [employee, date, start, end, breakText] = cells;

  if (employee === "") return { error: `line ${line}: employee is empty` };
  if (!isIsoDate(date)) return { error: `line ${line}: date "${date}" is not a real date like 2026-03-02` };

  const startMinute = minuteOfDay(start);
  if (startMinute === undefined) return { error: `line ${line}: start "${start}" is not a time like 09:00` };
  const endMinute = minuteOfDay(end);
  if (endMinute === undefined) return { error: `line ${line}: end "${end}" is not a time like 17:30` };
  if (endMinute <= startMinute) return { error: `line ${line}: end ${end} is not after start ${start}` };

  if (!/^\d+$/.test(breakText)) {
    return { error: `line ${line}: break_minutes "${breakText}" is not a whole number of minutes` };
  }
  const breakMinutes = Number(breakText);
  const paidMinutes = endMinute - startMinute - breakMinutes;
  if (paidMinutes < 0) {
    return { error: `line ${line}: break of ${breakMinutes} minutes is longer than the shift ${start}-${end}` };
  }

  return { shift: { employee, date, startMinute, endMinute, paidMinutes, line } };
}

function isIsoDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const parsed = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(text);
}

// Minutes since midnight for "H:MM" or "HH:MM" on a 24-hour clock, else undefined.
function minuteOfDay(text) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  if (match === null) return undefined;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  if (hours > 23 || minutes > 59) return undefined;
  return hours * 60 + minutes;
}
