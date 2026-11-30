// Paid hours per employee, regular and overtime, from a time-clock CSV.
// Usage: node hours.mjs shifts.csv
import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  try {
    const path = process.argv[2];
    if (path === undefined) throw new Error("usage: node hours.mjs shifts.csv");
    const shifts = parseShifts(readFileSync(path, "utf8"));
    console.log(JSON.stringify(totalsByEmployee(shifts)));
  } catch (error) {
    console.error(error.message);
    process.exit(1);
  }
}

// ---- Calculation: plain values in, plain values out ----

// Returns { employee: { regular, overtime } } sorted by employee name.
function totalsByEmployee(shifts) {
  const paidByEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = `${shift.employee}\n${shift.date}`;
    const paid = shift.endMinute - shift.startMinute - shift.breakMinutes;
    const day = paidByEmployeeDay.get(key) ?? { employee: shift.employee, paid: 0 };
    day.paid += paid;
    paidByEmployeeDay.set(key, day);
  }

  const totals = {};
  for (const { employee, paid } of paidByEmployeeDay.values()) {
    const regular = Math.min(paid, REGULAR_MINUTES_PER_DAY);
    const earlier = totals[employee] ?? { regular: 0, overtime: 0 };
    totals[employee] = {
      regular: earlier.regular + regular,
      overtime: earlier.overtime + paid - regular,
    };
  }

  const sorted = {};
  for (const employee of Object.keys(totals).sort()) sorted[employee] = totals[employee];
  return sorted;
}

// ---- Door: CSV text becomes valid shifts, or an error naming the line ----

// A shift is { employee, date, startMinute, endMinute, breakMinutes },
// with minutes counted from midnight. Every shift returned has
// startMinute < endMinute, a break shorter than the shift, and overlaps
// no other shift of the same employee on the same date.
function parseShifts(text) {
  const lines = text.replace(/^﻿/, "").split(/\r\n|\n|\r/);
  const header = splitFields(lines[0]);
  if (header.join(",") !== COLUMNS.join(",")) {
    throw new Error(`line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`);
  }

  const shifts = [];
  lines.forEach((line, index) => {
    if (index === 0 || line.trim() === "") return;
    const shift = parseShift(line, index + 1);
    rejectOverlap(shift, shifts, index + 1);
    shifts.push(shift);
  });
  return shifts;
}

function parseShift(line, lineNumber) {
  const fields = splitFields(line);
  if (fields.length !== COLUMNS.length) {
    throw new Error(`line ${lineNumber}: expected ${COLUMNS.length} columns, got ${fields.length}: "${line}"`);
  }
  const [employee, date, start, end, breakText] = fields;

  const fail = (problem) => {
    throw new Error(`line ${lineNumber}: ${problem}: "${line}"`);
  };

  if (employee === "") fail("employee is empty");
  if (!isRealDate(date)) fail(`date "${date}" is not a real YYYY-MM-DD date`);
  const startMinute = parseTime(start);
  if (startMinute === undefined) fail(`start "${start}" is not a time HH:MM`);
  const endMinute = parseTime(end);
  if (endMinute === undefined) fail(`end "${end}" is not a time HH:MM`);
  if (!/^\d+$/.test(breakText)) fail(`break_minutes "${breakText}" is not a whole number`);
  const breakMinutes = Number(breakText);

  if (endMinute <= startMinute) fail(`end ${end} is not after start ${start}`);
  if (breakMinutes >= endMinute - startMinute) {
    fail(`break of ${breakMinutes} minutes is not shorter than the ${endMinute - startMinute}-minute shift`);
  }
  return { employee, date, startMinute, endMinute, breakMinutes };
}

function rejectOverlap(shift, earlierShifts, lineNumber) {
  const clash = earlierShifts.find(
    (other) =>
      other.employee === shift.employee &&
      other.date === shift.date &&
      shift.startMinute < other.endMinute &&
      other.startMinute < shift.endMinute,
  );
  if (clash) {
    throw new Error(`line ${lineNumber}: shift of ${shift.employee} on ${shift.date} overlaps an earlier shift on that day`);
  }
}

function splitFields(line) {
  return line.split(",").map((field) => field.trim());
}

function isRealDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const date = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(text);
}

// Returns minutes from midnight, or undefined when text is not a 24-hour HH:MM time.
function parseTime(text) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  if (!match) return undefined;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  if (hours > 23 || minutes > 59) return undefined;
  return hours * 60 + minutes;
}
