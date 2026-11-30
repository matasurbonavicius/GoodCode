#!/usr/bin/env node
// Usage: node hours.mjs shifts.csv
// Prints regular/overtime paid minutes per employee as JSON.
// Rows that cannot be interpreted are skipped and reported on stderr.

import { readFileSync } from "node:fs";

const DAILY_REGULAR_MINUTES = 480;

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[i + 1] === '"') field += text[i++];
      else quoted = false;
    } else if (c === '"') {
      quoted = true;
    } else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += c;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows.filter((r) => r.some((f) => f.trim() !== ""));
}

function parseTime(s) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? h * 60 + min : null;
}

function isIsoDate(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

function paidMinutes([, date, start, end, breakText]) {
  if (!isIsoDate(date)) throw new Error(`invalid date "${date}"`);
  const from = parseTime(start);
  const to = parseTime(end);
  if (from === null) throw new Error(`invalid start "${start}"`);
  if (to === null) throw new Error(`invalid end "${end}"`);
  if (to <= from) throw new Error(`end ${end} is not after start ${start}`);
  if (!/^\d+$/.test(breakText)) throw new Error(`invalid break_minutes "${breakText}"`);
  const paid = to - from - Number(breakText);
  if (paid < 0) throw new Error("break is longer than the shift");
  return paid;
}

function main() {
  const path = process.argv[2];
  if (!path) {
    console.error("usage: node hours.mjs shifts.csv");
    process.exit(2);
  }

  const text = readFileSync(path, "utf8").replace(/^﻿/, "");
  const [header, ...rows] = parseCsv(text);
  const expected = ["employee", "date", "start", "end", "break_minutes"];
  if (!header || expected.some((name, i) => header[i]?.trim().toLowerCase() !== name)) {
    console.error(`error: expected header ${expected.join(",")}`);
    process.exit(1);
  }

  const dayMinutes = new Map(); // employee -> Map(date -> paid minutes)
  const seen = new Set();
  let skipped = 0;

  rows.forEach((raw, i) => {
    const line = i + 2; // 1-based, counting the header
    const fields = raw.map((f) => f.trim());
    // Blank break_minutes means no break.
    if (fields.length === 4) fields.push("0");
    if (fields.length === 5 && fields[4] === "") fields[4] = "0";
    try {
      if (fields.length !== 5) throw new Error(`expected 5 fields, got ${fields.length}`);
      if (fields[0] === "") throw new Error("missing employee");
      const key = fields.join("\0");
      if (seen.has(key)) throw new Error("duplicate of an earlier row");
      const paid = paidMinutes(fields);
      seen.add(key);
      const days = dayMinutes.get(fields[0]) ?? new Map();
      days.set(fields[1], (days.get(fields[1]) ?? 0) + paid);
      dayMinutes.set(fields[0], days);
    } catch (err) {
      skipped++;
      console.error(`line ${line}: skipped: ${err.message}`);
    }
  });

  const result = {};
  for (const name of [...dayMinutes.keys()].sort()) {
    let regular = 0;
    let overtime = 0;
    for (const paid of dayMinutes.get(name).values()) {
      regular += Math.min(paid, DAILY_REGULAR_MINUTES);
      overtime += Math.max(paid - DAILY_REGULAR_MINUTES, 0);
    }
    result[name] = { regular, overtime };
  }

  console.log(JSON.stringify(result));
  if (skipped > 0) console.error(`${skipped} row(s) skipped`);
}

main();
