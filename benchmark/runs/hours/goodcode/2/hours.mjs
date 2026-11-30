// Usage: node hours.mjs shifts.csv
// Prints each employee's regular and overtime paid minutes as JSON.
import { readFileSync } from "node:fs";
import { parseShifts } from "./shifts.mjs";
import { paidMinutesByEmployee } from "./paid.mjs";

try {
  const path = process.argv[2];
  if (path === undefined) throw new Error("usage: node hours.mjs shifts.csv");
  const shifts = parseShifts(readFileSync(path, "utf8"));
  console.log(JSON.stringify(paidMinutesByEmployee(shifts)));
} catch (error) {
  console.error(`hours: ${error.message}`);
  process.exit(1);
}
