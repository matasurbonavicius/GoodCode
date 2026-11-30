// Paid hours per employee, split into regular and overtime minutes.
// Usage: node hours.mjs shifts.csv
import { readFileSync } from "node:fs";

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

main();

function main() {
  const path = process.argv[2];
  if (path === undefined) fail("usage: node hours.mjs shifts.csv");

  try {
    const shifts = parseShifts(readFileSync(path, "utf8"));
    console.log(formatTotals(totalsByEmployee(shifts)));
  } catch (error) {
    fail(error.message);
  }
}

function fail(message) {
  console.error(message);
  process.exit(1);
}

// ---- Deciding: shifts in, totals out ----

function totalsByEmployee(shifts) {
  const paidByEmployeeAndDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    paidByEmployeeAndDay.set(key, (paidByEmployeeAndDay.get(key) ?? 0) + shift.paidMinutes);
  }

  const totals = new Map();
  for (const [key, paid] of paidByEmployeeAndDay) {
    const [employee] = JSON.parse(key);
    const soFar = totals.get(employee) ?? { regular: 0, overtime: 0 };
    totals.set(employee, {
      regular: soFar.regular + Math.min(paid, REGULAR_MINUTES_PER_DAY),
      overtime: soFar.overtime + Math.max(paid - REGULAR_MINUTES_PER_DAY, 0),
    });
  }
  return totals;
}

function formatTotals(totals) {
  const sortedNames = [...totals.keys()].sort();
  return JSON.stringify(Object.fromEntries(sortedNames.map((name) => [name, totals.get(name)])));
}

// ---- The door: CSV text in, valid shifts out, or one error naming every bad line ----

function parseShifts(text) {
  const lines = text.replace(/^﻿/, "").split(/\r\n|\n|\r/);
  const header = splitCsvLine(lines[0]).map((name) => name.trim());
  if (header.join(",") !== COLUMNS.join(",")) {
    throw new Error(`line 1: header must be "${COLUMNS.join(",")}", got "${lines[0]}"`);
  }

  const shifts = [];
  const problems = [];
  lines.forEach((line, index) => {
    const lineNumber = index + 1;
    if (lineNumber === 1 || line.trim() === "") return;
    try {
      shifts.push({ ...parseShift(line), lineNumber });
    } catch (error) {
      problems.push(`line ${lineNumber}: ${error.message}`);
    }
  });
  problems.push(...overlapProblems(shifts));

  if (problems.length > 0) throw new Error(problems.join("\n"));
  return shifts;
}

function parseShift(line) {
  const fields = splitCsvLine(line).map((field) => field.trim());
  if (fields.length !== COLUMNS.length) {
    throw new Error(`expected ${COLUMNS.length} fields, got ${fields.length}: ${line}`);
  }
  const [employee, date, start, end, breakText] = fields;

  if (employee === "") throw new Error("employee is empty");
  const startMinute = parseTime(start, "start");
  const endMinute = parseTime(end, "end");
  if (endMinute <= startMinute) throw new Error(`end ${end} is not after start ${start}`);
  const breakMinutes = parseBreakMinutes(breakText);
  const paidMinutes = endMinute - startMinute - breakMinutes;
  if (paidMinutes < 0) {
    throw new Error(`break of ${breakMinutes} minutes is longer than the shift ${start}-${end}`);
  }

  return { employee, date: parseDate(date), startMinute, endMinute, paidMinutes };
}

function parseDate(text) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const [year, month, day] = match ? match.slice(1).map(Number) : [];
  const calendar = new Date(Date.UTC(year, month - 1, day));
  const isRealDay =
    match !== null &&
    calendar.getUTCFullYear() === year &&
    calendar.getUTCMonth() === month - 1 &&
    calendar.getUTCDate() === day;
  if (!isRealDay) throw new Error(`date "${text}" is not a real date in the form YYYY-MM-DD`);
  return text;
}

function parseTime(text, columnName) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  const hours = match ? Number(match[1]) : NaN;
  const minutes = match ? Number(match[2]) : NaN;
  if (!(hours <= 23 && minutes <= 59)) {
    throw new Error(`${columnName} "${text}" is not a 24-hour time such as 09:00`);
  }
  return hours * 60 + minutes;
}

function parseBreakMinutes(text) {
  if (!/^\d+$/.test(text)) throw new Error(`break_minutes "${text}" is not a whole number`);
  return Number(text);
}

// Quotes are what spreadsheet editors add around names that contain a comma.
function splitCsvLine(line) {
  const fields = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const char = line[i];
    if (inQuotes && char === '"' && line[i + 1] === '"') {
      field += '"';
      i++;
    } else if (char === '"') {
      inQuotes = !inQuotes;
    } else if (char === "," && !inQuotes) {
      fields.push(field);
      field = "";
    } else {
      field += char;
    }
  }
  fields.push(field);
  return fields;
}

// The task says shifts do not overlap, so an overlap means a hand-edit went wrong
// (a duplicated row counts), and paid time would be counted twice.
function overlapProblems(shifts) {
  const byEmployeeAndDay = Map.groupBy(shifts, (s) => JSON.stringify([s.employee, s.date]));
  const problems = [];
  for (const group of byEmployeeAndDay.values()) {
    const ordered = [...group].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < ordered.length; i++) {
      const [earlier, later] = [ordered[i - 1], ordered[i]];
      if (later.startMinute < earlier.endMinute) {
        problems.push(
          `line ${later.lineNumber}: shift of ${later.employee} on ${later.date} overlaps the shift on line ${earlier.lineNumber}`,
        );
      }
    }
  }
  return problems;
}
