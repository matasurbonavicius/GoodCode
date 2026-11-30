// Paid hours per employee, split into regular and overtime.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  const [path] = process.argv.slice(2);
  if (path === undefined) {
    fail("usage: node hours.mjs shifts.csv");
  }

  let shifts;
  try {
    shifts = parseShifts(readFileSync(path, "utf8"), path);
  } catch (error) {
    fail(error.message);
  }

  process.stdout.write(JSON.stringify(totalsByEmployee(shifts)) + "\n");
}

function fail(message) {
  process.stderr.write(message + "\n");
  process.exit(1);
}

// ---- Deciding: shifts in, totals out ----

function totalsByEmployee(shifts) {
  const paidByEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    paidByEmployeeDay.set(key, (paidByEmployeeDay.get(key) ?? 0) + shift.paidMinutes);
  }

  const totals = new Map();
  for (const [key, paidMinutes] of paidByEmployeeDay) {
    const [employee] = JSON.parse(key);
    const total = totals.get(employee) ?? { regular: 0, overtime: 0 };
    total.regular += Math.min(paidMinutes, REGULAR_MINUTES_PER_DAY);
    total.overtime += Math.max(paidMinutes - REGULAR_MINUTES_PER_DAY, 0);
    totals.set(employee, total);
  }

  const names = [...totals.keys()].sort();
  return Object.fromEntries(names.map((name) => [name, totals.get(name)]));
}

// ---- The door: CSV text in, valid shifts out, or every problem reported ----

function parseShifts(text, path) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const header = lines[0].split(",").map((cell) => cell.trim());
  if (header.join(",") !== COLUMNS.join(",")) {
    throw new Error(`${path}: line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`);
  }

  const shifts = [];
  const problems = [];
  lines.forEach((line, index) => {
    const lineNumber = index + 1;
    if (lineNumber === 1 || line.trim() === "") return;
    try {
      shifts.push({ ...parseRow(line), lineNumber });
    } catch (error) {
      problems.push(`${path}: line ${lineNumber}: ${error.message}`);
    }
  });
  problems.push(...overlapProblems(shifts, path));

  if (problems.length > 0) {
    throw new Error(problems.join("\n"));
  }
  return shifts;
}

function parseRow(line) {
  const cells = line.split(",").map((cell) => cell.trim());
  if (cells.length !== COLUMNS.length) {
    throw new Error(`expected ${COLUMNS.length} columns, got ${cells.length}: "${line}"`);
  }
  const [employee, date, start, end, breakMinutes] = cells;

  if (employee === "") throw new Error("employee is blank");
  const validDate = parseDate(date);
  const startMinute = parseTimeOfDay(start, "start");
  const endMinute = parseTimeOfDay(end, "end");
  if (endMinute <= startMinute) {
    throw new Error(`end ${end} must be after start ${start} on the same day`);
  }
  const unpaidBreak = parseBreakMinutes(breakMinutes);
  const shiftMinutes = endMinute - startMinute;
  if (unpaidBreak > shiftMinutes) {
    throw new Error(`break of ${unpaidBreak} minutes is longer than the ${shiftMinutes}-minute shift`);
  }

  return {
    employee,
    date: validDate,
    startMinute,
    endMinute,
    paidMinutes: shiftMinutes - unpaidBreak,
  };
}

function parseDate(text) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (match === null) throw new Error(`date "${text}" must look like 2026-03-02`);
  const [, year, month, day] = match.map(Number);
  const calendar = new Date(Date.UTC(year, month - 1, day));
  const isRealDay =
    calendar.getUTCFullYear() === year &&
    calendar.getUTCMonth() === month - 1 &&
    calendar.getUTCDate() === day;
  if (!isRealDay) throw new Error(`date "${text}" does not exist`);
  return text;
}

function parseTimeOfDay(text, columnName) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  if (match === null) throw new Error(`${columnName} "${text}" must look like 09:00`);
  const [, hours, minutes] = match.map(Number);
  if (hours > 23 || minutes > 59) throw new Error(`${columnName} "${text}" is not a time of day`);
  return hours * 60 + minutes;
}

function parseBreakMinutes(text) {
  if (!/^\d+$/.test(text)) {
    throw new Error(`break_minutes "${text}" must be a whole number of minutes, 0 or more`);
  }
  return Number(text);
}

function overlapProblems(shifts, path) {
  const byEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    byEmployeeDay.set(key, [...(byEmployeeDay.get(key) ?? []), shift]);
  }

  const problems = [];
  for (const sameDay of byEmployeeDay.values()) {
    const byStart = [...sameDay].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < byStart.length; i++) {
      const earlier = byStart[i - 1];
      const later = byStart[i];
      if (later.startMinute < earlier.endMinute) {
        problems.push(
          `${path}: line ${later.lineNumber}: shift of ${later.employee} on ${later.date} overlaps the shift on line ${earlier.lineNumber}`,
        );
      }
    }
  }
  return problems;
}
