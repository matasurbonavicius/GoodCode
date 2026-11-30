import { readFileSync } from 'node:fs';

const REGULAR_MINUTES_PER_DAY = 480;
const COLUMNS = ['employee', 'date', 'start', 'end', 'break_minutes'];

class InputError extends Error {}

// ---- Door: CSV text -> validated shifts ------------------------------------

function parseTime(text, where) {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(text);
  if (!match) throw new InputError(`${where}: "${text}" is not a 24-hour time like 09:00`);
  return Number(match[1]) * 60 + Number(match[2]);
}

function parseDate(text, where) {
  const valid =
    /^\d{4}-\d{2}-\d{2}$/.test(text) &&
    new Date(`${text}T00:00:00Z`).toISOString().startsWith(text);
  if (!valid) throw new InputError(`${where}: "${text}" is not an ISO date like 2026-03-02`);
  return text;
}

function parseBreak(text, where) {
  if (!/^\d+$/.test(text)) throw new InputError(`${where}: "${text}" is not a whole number of minutes`);
  return Number(text);
}

// Minutes since midnight for start and end; paidMinutes is already net of the break.
function parseShift(line, lineNumber) {
  const where = `line ${lineNumber}`;
  const fields = line.split(',').map((field) => field.trim());
  if (fields.length !== COLUMNS.length) {
    throw new InputError(`${where}: expected ${COLUMNS.length} fields, found ${fields.length}`);
  }
  const [employee, date, startText, endText, breakText] = fields;
  if (employee === '') throw new InputError(`${where}: employee is empty`);

  const start = parseTime(startText, `${where} start`);
  const end = parseTime(endText, `${where} end`);
  if (end <= start) throw new InputError(`${where}: end ${endText} is not after start ${startText}`);

  const breakMinutes = parseBreak(breakText, `${where} break_minutes`);
  const paidMinutes = end - start - breakMinutes;
  if (paidMinutes < 0) throw new InputError(`${where}: break of ${breakMinutes} minutes is longer than the shift`);

  return { employee, date: parseDate(date, `${where} date`), start, end, paidMinutes };
}

function parseShifts(text) {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/);
  const header = lines[0].split(',').map((field) => field.trim());
  if (header.join(',') !== COLUMNS.join(',')) {
    throw new InputError(`line 1: header must be ${COLUMNS.join(',')}`);
  }
  const shifts = [];
  lines.forEach((line, index) => {
    if (index > 0 && line.trim() !== '') shifts.push(parseShift(line, index + 1));
  });
  return shifts;
}

// ---- Logic: shifts -> totals per employee ----------------------------------

function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return groups;
}

function assertNoOverlap(dayShifts) {
  const ordered = [...dayShifts].sort((a, b) => a.start - b.start);
  ordered.slice(1).forEach((shift, index) => {
    if (shift.start < ordered[index].end) {
      const { employee, date } = shift;
      throw new InputError(`${employee} on ${date}: shifts overlap`);
    }
  });
}

function splitDay(paidMinutes) {
  return {
    regular: Math.min(paidMinutes, REGULAR_MINUTES_PER_DAY),
    overtime: Math.max(paidMinutes - REGULAR_MINUTES_PER_DAY, 0),
  };
}

function totalsByEmployee(shifts) {
  const totals = {};
  for (const [employee, employeeShifts] of groupBy(shifts, (shift) => shift.employee)) {
    totals[employee] = { regular: 0, overtime: 0 };
    for (const dayShifts of groupBy(employeeShifts, (shift) => shift.date).values()) {
      assertNoOverlap(dayShifts);
      const day = splitDay(dayShifts.reduce((sum, shift) => sum + shift.paidMinutes, 0));
      totals[employee].regular += day.regular;
      totals[employee].overtime += day.overtime;
    }
  }
  return totals;
}

function sortedByName(totals) {
  return Object.fromEntries(Object.entries(totals).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
}

// ---- Heart -----------------------------------------------------------------

function main(argv) {
  if (argv.length !== 1) throw new InputError('usage: node hours.mjs shifts.csv');
  const shifts = parseShifts(readFileSync(argv[0], 'utf8'));
  console.log(JSON.stringify(sortedByName(totalsByEmployee(shifts))));
}

try {
  main(process.argv.slice(2));
} catch (error) {
  if (!(error instanceof InputError) && error.code !== 'ENOENT') throw error;
  console.error(error.message);
  process.exit(1);
}
