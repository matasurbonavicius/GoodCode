// The door: turns the text of shifts.csv into validated shifts, or throws an
// error naming the line. Nothing past this file sees raw text.

const COLUMNS = ["employee", "date", "start", "end", "break_minutes"];

export function parseShifts(text) {
  const rows = splitRows(text.replace(/^﻿/, ""));
  const [header, ...body] = rows;
  if (header === undefined || header.fields.join(",") !== COLUMNS.join(",")) {
    throw new Error(`Line 1: header must be "${COLUMNS.join(",")}"`);
  }
  const shifts = body.map(parseShift);
  rejectOverlaps(shifts);
  return shifts;
}

// Blank lines are skipped: editors leave them at the end of a file.
function splitRows(text) {
  return text
    .split(/\r?\n/)
    .map((line, index) => ({ lineNumber: index + 1, fields: splitFields(line) }))
    .filter((row) => row.fields.join("") !== "");
}

function splitFields(line) {
  const fields = [];
  for (const match of line.matchAll(/\s*(?:"((?:[^"]|"")*)"|([^,]*?))\s*(?:,|$)/g)) {
    fields.push(match[1] !== undefined ? match[1].replaceAll('""', '"') : match[2]);
    if (match.index + match[0].length >= line.length) break;
  }
  return fields;
}

function parseShift({ lineNumber, fields }) {
  const fail = (message) => {
    throw new Error(`Line ${lineNumber}: ${message} (${fields.join(",")})`);
  };
  if (fields.length !== COLUMNS.length) {
    fail(`expected ${COLUMNS.length} columns, found ${fields.length}`);
  }
  const [employee, date, startText, endText, breakText] = fields;
  if (employee === "") fail("employee is empty");
  if (!isCalendarDate(date)) fail(`date "${date}" is not a real date like 2026-03-02`);
  const startMinute = parseTimeOfDay(startText);
  if (startMinute === undefined) fail(`start "${startText}" is not a time like 09:00`);
  const endMinute = parseTimeOfDay(endText);
  if (endMinute === undefined) fail(`end "${endText}" is not a time like 17:30`);
  if (endMinute <= startMinute) fail("end must be after start");
  if (!/^\d+$/.test(breakText)) fail(`break_minutes "${breakText}" is not a whole number`);
  const breakMinutes = Number(breakText);
  if (breakMinutes > endMinute - startMinute) fail("break is longer than the shift");

  return { lineNumber, employee, date, startMinute, endMinute, breakMinutes };
}

function isCalendarDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  return new Date(`${text}T00:00:00Z`).toISOString().startsWith(text);
}

// Minutes since midnight, or undefined when the text is not a 24-hour time.
function parseTimeOfDay(text) {
  const match = /^(\d{2}):(\d{2})$/.exec(text);
  if (!match) return undefined;
  const [hours, minutes] = [Number(match[1]), Number(match[2])];
  if (hours > 23 || minutes > 59) return undefined;
  return hours * 60 + minutes;
}

function rejectOverlaps(shifts) {
  const byEmployeeDay = Map.groupBy(shifts, (s) => `${s.employee}\n${s.date}`);
  for (const group of byEmployeeDay.values()) {
    const ordered = group.toSorted((a, b) => a.startMinute - b.startMinute);
    for (let i = 1; i < ordered.length; i++) {
      const [earlier, later] = [ordered[i - 1], ordered[i]];
      if (later.startMinute < earlier.endMinute) {
        throw new Error(
          `Lines ${earlier.lineNumber} and ${later.lineNumber}: shifts of ${later.employee} on ${later.date} overlap`,
        );
      }
    }
  }
}
