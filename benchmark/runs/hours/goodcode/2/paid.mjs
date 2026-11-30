// Paid minutes per employee, split into regular and overtime. Pure: values in, values out.
import { REGULAR_MINUTES_PER_DAY } from "./shifts.mjs";

// Returns { [employee]: { regular, overtime } } sorted by employee name.
export function paidMinutesByEmployee(shifts) {
  const paidPerEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = JSON.stringify([shift.employee, shift.date]);
    paidPerEmployeeDay.set(key, (paidPerEmployeeDay.get(key) ?? 0) + paidMinutes(shift));
  }

  const totals = {};
  for (const [key, paid] of paidPerEmployeeDay) {
    const [employee] = JSON.parse(key);
    const regular = Math.min(paid, REGULAR_MINUTES_PER_DAY);
    const before = totals[employee] ?? { regular: 0, overtime: 0 };
    totals[employee] = { regular: before.regular + regular, overtime: before.overtime + paid - regular };
  }
  return Object.fromEntries(Object.entries(totals).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
}

function paidMinutes({ startMinute, endMinute, breakMinutes }) {
  return endMinute - startMinute - breakMinutes;
}
