// Paid hours per employee, split into regular and overtime.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  const [path] = process.argv.slice(2);
  if (path === undefined) {
    exitWithErrors(["usage: node hours.mjs shifts.csv"]);
  }

  const { shifts, errors } = parseShifts(readFileSync(path, "utf8"));
  if (errors.length > 0) {
    exitWithErrors(errors.map((error) => `${path}: ${error}`));
  }

  console.log(JSON.stringify(totalsByEmployee(shifts)));
}

function exitWithErrors(messages) {
  console.error(messages.join("\n"));
  process.exit(1);
}

// ---- Logic: takes shifts, returns totals ----

// A shift is { employee, date, startMinute, endMinute, breakMinutes }.
// Minutes of the day are counted from midnight.
function totalsByEmployee(shifts) {
  const paidByEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    const paid = shift.endMinute - shift.startMinute - shift.breakMinutes;
    paidByEmployeeDay.set(key, (paidByEmployeeDay.get(key) ?? 0) + paid);
  }

  const totals = new Map();
  for (const [key, paid] of paidByEmployeeDay) {
    const [employee] = JSON.parse(key);
    const regular = Math.min(paid, REGULAR_MINUTES_PER_DAY);
    const overtime = paid - regular;
    const soFar = totals.get(employee) ?? { regular: 0, overtime: 0 };
    totals.set(employee, {
      regular: soFar.regular + regular,
      overtime: soFar.overtime + overtime,
    });
  }

  const sortedNames = [...totals.keys()].sort();
  return Object.fromEntries(sortedNames.map((name) => [name, totals.get(name)]));
}

// ---- Door: the CSV text becomes valid shifts, or a list of errors ----

function parseShifts(text) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const errors = [];

  const header = lines[0].split(",").map((name) => name.trim());
  if (header.join(",") !== COLUMNS.join(",")) {
    return { shifts: [], errors: [`line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`] };
  }

  const shifts = [];
  lines.forEach((line, index) => {
    const lineNumber = index + 1;
    if (lineNumber === 1) return;
    if (line.trim() === "") return;
    const result = parseShiftLine(line);
    if (result.error !== undefined) {
      errors.push(`line ${lineNumber}: ${result.error} (in "${line}")`);
      return;
    }
    shifts.push({ ...result.shift, lineNumber });
  });

  errors.push(...findOverlaps(shifts));
  return { shifts, errors };
}

function parseShiftLine(line) {
  const fields = line.split(",").map((field) => field.trim());
  if (fields.length !== COLUMNS.length) {
    return { error: `expected ${COLUMNS.length} columns, found ${fields.length}` };
  }
  const [employee, date, start, end, breakText] = fields;

  if (employee === "") return { error: "employee is empty" };
  if (!isRealIsoDate(date)) return { error: `date "${date}" is not a real date like 2026-03-02` };

  const startMinute = parseTime(start);
  if (startMinute === undefined) return { error: `start "${start}" is not a time like 09:00` };
  const endMinute = parseTime(end);
  if (endMinute === undefined) return { error: `end "${end}" is not a time like 17:30` };
  if (endMinute <= startMinute) return { error: `end ${end} is not after start ${start}` };

  if (!/^\d+$/.test(breakText)) {
    return { error: `break_minutes "${breakText}" is not a whole number of minutes` };
  }
  const breakMinutes = Number(breakText);
  if (breakMinutes > endMinute - startMinute) {
    return { error: `break of ${breakMinutes} minutes is longer than the shift (${start}-${end})` };
  }

  return { shift: { employee, date, startMinute, endMinute, breakMinutes } };
}

function isRealIsoDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const parsed = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(text);
}

// Returns minutes since midnight, or undefined when the text is not a 24-hour time.
function parseTime(text) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  if (match === null) return undefined;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  if (hours > 23 || minutes > 59) return undefined;
  return hours * 60 + minutes;
}

// Overlapping shifts would be paid twice, so they are rejected rather than added up.
function findOverlaps(shifts) {
  const byEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = `${shift.employee} on ${shift.date}`;
    byEmployeeDay.set(key, [...(byEmployeeDay.get(key) ?? []), shift]);
  }

  const errors = [];
  for (const [key, day] of byEmployeeDay) {
    const byStart = [...day].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < byStart.length; i++) {
      const [earlier, later] = [byStart[i - 1], byStart[i]];
      if (later.startMinute < earlier.endMinute) {
        errors.push(`lines ${earlier.lineNumber} and ${later.lineNumber}: shifts of ${key} overlap`);
      }
    }
  }
  return errors;
}
