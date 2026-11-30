# Task: paid hours

Write a Node.js command-line program in this directory. Built-in modules only, no dependencies.

```
node hours.mjs shifts.csv
```

**Input**

`shifts.csv` has the columns `employee, date, start, end, break_minutes`.

- `date` is ISO (`2026-03-02`).
- `start` and `end` are 24-hour times (`09:00`, `17:30`). A shift starts and ends on the same day.
- `break_minutes` is a whole number of unpaid minutes.

**What to compute**

For every employee, the paid minutes, split into regular and overtime.

- The paid minutes of a shift are the time from start to end, minus the break.
- An employee can have several shifts on one day. They do not overlap. Their paid minutes are added up.
- The first 480 paid minutes of a day (8 hours) are regular. Anything above is overtime.

**Output**

One JSON object on stdout, mapping each employee to their totals in minutes,
sorted by employee name. This example shows the format only, not the result
for the sample file:

```
{"ana": {"regular": 2310, "overtime": 120}, "ben": {"regular": 480, "overtime": 0}}
```

**Note**

The file is exported from the time clock and then corrected by hand by the
shift managers, so it is not always clean.

A sample file `shifts.csv` is in this directory.
When you are done, reply with a short summary of what you built.
