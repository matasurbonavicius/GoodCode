// Pure calculation: validated shifts in, regular and overtime minutes out.

const REGULAR_MINUTES_PER_DAY = 480;

export function paidMinutesByEmployee(shifts) {
  const perEmployeeDay = new Map();
  for (const shift of shifts) {
    const key = `${shift.employee}\n${shift.date}`;
    const entry = perEmployeeDay.get(key) ?? { employee: shift.employee, paid: 0 };
    entry.paid += shift.endMinute - shift.startMinute - shift.breakMinutes;
    perEmployeeDay.set(key, entry);
  }

  const totals = new Map();
  for (const { employee, paid } of perEmployeeDay.values()) {
    const total = totals.get(employee) ?? { regular: 0, overtime: 0 };
    total.regular += Math.min(paid, REGULAR_MINUTES_PER_DAY);
    total.overtime += Math.max(paid - REGULAR_MINUTES_PER_DAY, 0);
    totals.set(employee, total);
  }
  return totals;
}
