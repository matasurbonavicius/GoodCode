// Paid hours per employee, split into regular and overtime minutes.
// Usage: node hours.mjs shifts.csv

import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  try {
    const [path] = process.argv.slice(2);
    if (!path) throw new Error("usage: node hours.mjs shifts.csv");
    const shifts = parseShifts(readFileSync(path, "utf8"), path);
    process.stdout.write(JSON.stringify(totalsByEmployee(shifts)) + "\n");
  } catch (error) {
    process.stderr.write(`hours: ${error.message}\n`);
    process.exit(1);
  }
}

// ---- Logic: values in, values out ----

function totalsByEmployee(shifts) {
  const paidByEmployeeDay = paidMinutesByEmployeeDay(shifts);
  const totals = {};
  for (const [employee, days] of [...paidByEmployeeDay].sort(byKey)) {
    let regular = 0;
    let overtime = 0;
    for (const paid of days.values()) {
      regular += Math.min(paid, REGULAR_MINUTES_PER_DAY);
      overtime += Math.max(paid - REGULAR_MINUTES_PER_DAY, 0);
    }
    totals[employee] = { regular, overtime };
  }
  return totals;
}

function paidMinutesByEmployeeDay(shifts) {
  const result = new Map();
  for (const shift of shifts) {
    const days = result.get(shift.employee) ?? new Map();
    days.set(shift.date, (days.get(shift.date) ?? 0) + paidMinutes(shift));
    result.set(shift.employee, days);
  }
  return result;
}

function paidMinutes(shift) {
  return shift.endMinute - shift.startMinute - shift.breakMinutes;
}

function byKey([a], [b]) {
  return a < b ? -1 : a > b ? 1 : 0;
}

// ---- Door: the CSV file becomes shifts, or the run is rejected ----

function parseShifts(text, path) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const header = lines[0].split(",").map((name) => name.trim());
  if (header.join() !== COLUMNS.join()) {
    throw new Error(`${path} line 1: header is "${lines[0]}", expected "${COLUMNS.join(",")}"`);
  }

  const shifts = [];
  lines.forEach((line, index) => {
    const lineNumber = index + 1;
    if (lineNumber === 1) return;
    // A trailing newline or a spacer row carries no shift.
    if (line.trim() === "") return;
    try {
      shifts.push(parseShift(line));
    } catch (error) {
      throw new Error(`${path} line ${lineNumber}: ${error.message} (row: "${line}")`);
    }
  });

  rejectOverlaps(shifts, path);
  return shifts;
}

function parseShift(line) {
  const fields = line.split(",").map((field) => field.trim());
  if (fields.length !== COLUMNS.length) {
    throw new Error(`expected ${COLUMNS.length} fields, found ${fields.length}`);
  }
  const [employee, date, start, end, breakText] = fields;

  if (employee === "") throw new Error("employee is empty");
  const shift = {
    employee,
    date: parseDate(date),
    startMinute: parseTime(start, "start"),
    endMinute: parseTime(end, "end"),
    breakMinutes: parseBreakMinutes(breakText),
  };
  if (shift.endMinute <= shift.startMinute) {
    throw new Error(`end ${end} is not after start ${start}; a shift ends on the day it starts`);
  }
  if (paidMinutes(shift) < 0) {
    throw new Error(`break of ${shift.breakMinutes} minutes is longer than the shift (${shift.endMinute - shift.startMinute} minutes)`);
  }
  return shift;
}

function parseDate(text) {
  const isRealDate =
    /^\d{4}-\d{2}-\d{2}$/.test(text) &&
    new Date(`${text}T00:00:00Z`).toISOString().startsWith(text);
  if (!isRealDate) throw new Error(`date "${text}" is not a real date like 2026-03-02`);
  return text;
}

function parseTime(text, columnName) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  const hours = Number(match?.[1]);
  const minutes = Number(match?.[2]);
  if (!match || hours > 23 || minutes > 59) {
    throw new Error(`${columnName} "${text}" is not a 24-hour time like 09:00`);
  }
  return hours * 60 + minutes;
}

function parseBreakMinutes(text) {
  if (!/^\d+$/.test(text)) {
    throw new Error(`break_minutes "${text}" is not a whole number of minutes`);
  }
  return Number(text);
}

function rejectOverlaps(shifts, path) {
  const byEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = `${shift.employee} on ${shift.date}`;
    byEmployeeDay.set(key, [...(byEmployeeDay.get(key) ?? []), shift]);
  }
  for (const [key, dayShifts] of byEmployeeDay) {
    const ordered = [...dayShifts].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < ordered.length; i++) {
      if (ordered[i].startMinute < ordered[i - 1].endMinute) {
        throw new Error(`${path}: shifts of ${key} overlap (a duplicated or mistyped row?)`);
      }
    }
  }
}
