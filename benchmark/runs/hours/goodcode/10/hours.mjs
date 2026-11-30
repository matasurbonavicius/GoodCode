// Usage: node hours.mjs shifts.csv
// Prints each employee's regular and overtime paid minutes as JSON.

import { readFileSync } from "node:fs";
import { parseShifts } from "./parse-shifts.mjs";
import { paidMinutesByEmployee } from "./paid-minutes.mjs";

function main(args) {
  if (args.length !== 1) throw new Error("Usage: node hours.mjs shifts.csv");
  const shifts = parseShifts(readFileSync(args[0], "utf8"));
  const totals = paidMinutesByEmployee(shifts);
  const sortedNames = [...totals.keys()].sort();
  console.log(JSON.stringify(Object.fromEntries(sortedNames.map((name) => [name, totals.get(name)]))));
}

try {
  main(process.argv.slice(2));
} catch (error) {
  console.error(`hours: ${error.message}`);
  process.exit(1);
}
