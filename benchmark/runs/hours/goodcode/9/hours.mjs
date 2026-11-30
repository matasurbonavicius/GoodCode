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

  let text;
  try {
    text = readFileSync(path, "utf8");
  } catch (error) {
    fail(`cannot read ${path}: ${error.message}`);
  }

  const { shifts, problems } = parseShifts(text);
  problems.push(...findOverlaps(shifts));
  if (problems.length > 0) {
    fail(`${path} has ${problems.length} problem(s), nothing computed:\n` + problems.join("\n"));
  }

  process.stdout.write(JSON.stringify(totalsByEmployee(shifts)) + "\n");
}

function fail(message) {
  process.stderr.write(message + "\n");
  process.exit(1);
}

// ---- Door: CSV text -> shifts, or a list of problems naming the line ----

function parseShifts(text) {
  // Time-clock exports and spreadsheets often start with a byte order mark.
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const header = lines[0].split(",").map((name) => name.trim());
  if (header.join(",") !== COLUMNS.join(",")) {
    return { shifts: [], problems: [`line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`] };
  }

  const shifts = [];
  const problems = [];
  lines.forEach((line, index) => {
    const lineNumber = index + 1;
    if (lineNumber === 1 || line.trim() === "") return;
    const result = parseShift(line, lineNumber);
    if (result.problem) problems.push(`line ${lineNumber}: ${result.problem}`);
    else shifts.push(result.shift);
  });
  return { shifts, problems };
}

// A shift is { employee, date, startMinute, endMinute, breakMinutes, lineNumber }.
// Minutes of the day are 0..1439; the break fits inside the shift.
function parseShift(line, lineNumber) {
  const fields = line.split(",").map((field) => field.trim());
  if (fields.length !== COLUMNS.length) {
    return { problem: `expected ${COLUMNS.length} fields, got ${fields.length}: "${line}"` };
  }
  const [employee, date, start, end, breakText] = fields;

  if (employee === "") return { problem: "employee is empty" };
  if (!isRealDate(date)) return { problem: `date "${date}" is not a calendar date like 2026-03-02` };

  const startMinute = parseTimeOfDay(start);
  if (startMinute === undefined) return { problem: `start "${start}" is not a 24-hour time like 09:00` };
  const endMinute = parseTimeOfDay(end);
  if (endMinute === undefined) return { problem: `end "${end}" is not a 24-hour time like 17:30` };
  if (endMinute <= startMinute) return { problem: `end ${end} is not after start ${start}` };

  if (!/^\d+$/.test(breakText)) return { problem: `break_minutes "${breakText}" is not a whole number` };
  const breakMinutes = Number(breakText);
  if (breakMinutes > endMinute - startMinute) {
    return { problem: `break of ${breakMinutes} minutes is longer than the shift ${start}-${end}` };
  }

  return { shift: { employee, date, startMinute, endMinute, breakMinutes, lineNumber } };
}

function isRealDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const parsed = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(text);
}

function parseTimeOfDay(text) {
  const match = /^(\d{2}):(\d{2})$/.exec(text);
  if (match === null) return undefined;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  if (hours > 23 || minutes > 59) return undefined;
  return hours * 60 + minutes;
}

// Shifts of one employee on one day must not overlap; a hand-corrected file can break that.
function findOverlaps(shifts) {
  const problems = [];
  for (const dayShifts of groupBy(shifts, (shift) => `${shift.employee}\n${shift.date}`).values()) {
    const byStart = [...dayShifts].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < byStart.length; i++) {
      const earlier = byStart[i - 1];
      const later = byStart[i];
      if (later.startMinute < earlier.endMinute) {
        problems.push(
          `lines ${earlier.lineNumber} and ${later.lineNumber}: shifts of ${later.employee} on ${later.date} overlap`,
        );
      }
    }
  }
  return problems;
}

// ---- Logic: shifts -> totals ----

function totalsByEmployee(shifts) {
  const totals = {};
  const employees = [...new Set(shifts.map((shift) => shift.employee))].sort();
  for (const employee of employees) {
    const days = groupBy(
      shifts.filter((shift) => shift.employee === employee),
      (shift) => shift.date,
    );
    let regular = 0;
    let overtime = 0;
    for (const dayShifts of days.values()) {
      const paid = dayShifts.reduce((sum, shift) => sum + paidMinutes(shift), 0);
      regular += Math.min(paid, REGULAR_MINUTES_PER_DAY);
      overtime += Math.max(paid - REGULAR_MINUTES_PER_DAY, 0);
    }
    totals[employee] = { regular, overtime };
  }
  return totals;
}

function paidMinutes(shift) {
  return shift.endMinute - shift.startMinute - shift.breakMinutes;
}

function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return groups;
}
