// The door: turns the text of shifts.csv into validated shifts, or throws an
// Error naming the line and what is wrong.

const HEADER = ["employee", "date", "start", "end", "break_minutes"];
const REGULAR_MINUTES_PER_DAY = 480;

export { REGULAR_MINUTES_PER_DAY };

// Returns [{ employee, date, startMinute, endMinute, breakMinutes, line }].
export function parseShifts(text) {
  const rows = splitRows(text);
  const header = rows.shift();
  if (header === undefined || header.fields.join(",") !== HEADER.join(",")) {
    throw new Error(`line 1: header must be "${HEADER.join(",")}"`);
  }
  const shifts = rows.map(parseShift);
  rejectOverlaps(shifts);
  return shifts;
}

function splitRows(text) {
  const withoutBom = text.replace(/^﻿/, "");
  return withoutBom
    .split(/\r\n|\n|\r/)
    .map((raw, index) => ({ line: index + 1, raw }))
    .filter(({ raw }) => raw.trim() !== "")
    .map(({ line, raw }) => ({ line, fields: raw.split(",").map((f) => f.trim()) }));
}

function parseShift({ line, fields }) {
  if (fields.length !== HEADER.length) {
    throw new Error(`line ${line}: expected ${HEADER.length} columns, found ${fields.length}`);
  }
  const [employee, date, start, end, breakText] = fields;
  if (employee === "") throw new Error(`line ${line}: employee is empty`);
  const startMinute = parseTime(start, "start", line);
  const endMinute = parseTime(end, "end", line);
  const breakMinutes = parseWholeNumber(breakText, "break_minutes", line);
  if (endMinute <= startMinute) {
    throw new Error(`line ${line}: end ${end} is not after start ${start}`);
  }
  if (breakMinutes > endMinute - startMinute) {
    throw new Error(`line ${line}: break of ${breakMinutes} minutes is longer than the shift (${endMinute - startMinute} minutes)`);
  }
  return { employee, date: parseDate(date, line), startMinute, endMinute, breakMinutes, line };
}

function parseDate(text, line) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const [year, month, day] = match ? match.slice(1).map(Number) : [];
  const real = match && new Date(Date.UTC(year, month - 1, day));
  const isRealDay =
    real && real.getUTCFullYear() === year && real.getUTCMonth() === month - 1 && real.getUTCDate() === day;
  if (!isRealDay) throw new Error(`line ${line}: date "${text}" is not an ISO date like 2026-03-02`);
  return text;
}

function parseTime(text, column, line) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(text);
  const [hours, minutes] = match ? match.slice(1).map(Number) : [];
  if (!match || hours > 23 || minutes > 59) {
    throw new Error(`line ${line}: ${column} "${text}" is not a 24-hour time like 09:00`);
  }
  return hours * 60 + minutes;
}

function parseWholeNumber(text, column, line) {
  if (!/^\d+$/.test(text)) {
    throw new Error(`line ${line}: ${column} "${text}" is not a whole number of minutes`);
  }
  return Number(text);
}

function rejectOverlaps(shifts) {
  const byDay = new Map();
  for (const shift of shifts) {
    const key = `${shift.employee}|${shift.date}`;
    byDay.set(key, [...(byDay.get(key) ?? []), shift]);
  }
  for (const day of byDay.values()) {
    const ordered = [...day].sort((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < ordered.length; i++) {
      if (ordered[i].startMinute < ordered[i - 1].endMinute) {
        throw new Error(
          `lines ${ordered[i - 1].line} and ${ordered[i].line}: shifts of ${ordered[i].employee} on ${ordered[i].date} overlap`,
        );
      }
    }
  }
}
