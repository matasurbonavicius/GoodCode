#!/usr/bin/env python3
"""Outstanding balance per customer, in EUR.

usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed at the boundary into typed values (Invoice, rates dict,
date). Anything that does not make sense is rejected with an error naming the
file and row; nothing is defaulted or clamped. All problems found in the input
files are reported together, then the program exits with status 2.
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
CENT = Decimal("0.01")
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")

AMOUNT_RE = re.compile(r"[0-9]+\.[0-9]{2}")
RATE_RE = re.compile(r"[0-9]+(\.[0-9]+)?")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")


class InputError(Exception):
    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: date | None


def parse_date(text, what):
    if not DATE_RE.fullmatch(text):
        raise ValueError(f"{what} {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what} {text!r} is not a real calendar date") from None


def parse_amount(text):
    if not AMOUNT_RE.fullmatch(text):
        raise ValueError(f"amount {text!r} is not a number with exactly two decimals")
    value = Decimal(text)
    if value <= 0:
        raise ValueError(f"amount {text!r} must be positive")
    return value


def parse_rates(path):
    def no_dupes(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError(f"duplicate currency {k!r}")
            d[k] = v
        return d

    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f, object_pairs_hook=no_dupes,
                            parse_constant=lambda c: (_ for _ in ()).throw(
                                ValueError(f"invalid constant {c}")))
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror}"])
    except ValueError as e:  # includes JSONDecodeError and UnicodeDecodeError
        raise InputError([f"{path}: {e}"])
    if not isinstance(raw, dict):
        raise InputError([f"{path}: expected a JSON object of currency -> rate"])
    problems, rates = [], {}
    for code, value in raw.items():
        if not CURRENCY_RE.fullmatch(code):
            problems.append(f"{path}: currency code {code!r} is not three upper-case letters")
        elif code == "EUR":
            problems.append(f"{path}: EUR must not be listed")
        elif not isinstance(value, str):
            problems.append(f"{path}: rate for {code} must be a string, got {value!r}")
        elif not RATE_RE.fullmatch(value) or Decimal(value) <= 0:
            problems.append(f"{path}: rate for {code} {value!r} is not a positive decimal number")
        else:
            rates[code] = Decimal(value)
    if problems:
        raise InputError(problems)
    return rates


def parse_invoices(path, rates):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror}"])
    except (UnicodeDecodeError, csv.Error) as e:
        raise InputError([f"{path}: {e}"])
    if not rows:
        raise InputError([f"{path}: file is empty (no header)"])
    if rows[0] != COLUMNS:
        raise InputError([f"{path}:1: header must be {','.join(COLUMNS)}, got {','.join(rows[0])}"])

    problems, invoices, seen = [], [], {}
    for lineno, row in enumerate(rows[1:], start=2):
        if not row:  # blank line
            problems.append(f"{path}:{lineno}: blank line")
            continue
        where = f"{path}:{lineno}"
        if len(row) != len(COLUMNS):
            problems.append(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
            continue
        rec = dict(zip(COLUMNS, row))
        errs = []
        for key in ("invoice_id", "customer"):
            if rec[key] == "" or rec[key] != rec[key].strip():
                errs.append(f"{key} {rec[key]!r} must be non-empty without surrounding whitespace")
        if rec["invoice_id"] in seen:
            errs.append(f"duplicate invoice_id {rec['invoice_id']!r} (first on line {seen[rec['invoice_id']]})")
        else:
            seen[rec["invoice_id"]] = lineno

        def attempt(fn, *a):
            try:
                return fn(*a)
            except ValueError as e:
                errs.append(str(e))

        amount = attempt(parse_amount, rec["amount"])
        due = attempt(parse_date, rec["due_date"], "due_date")
        paid = attempt(parse_date, rec["paid_date"], "paid_date") if rec["paid_date"] != "" else None
        cur = rec["currency"]
        if not CURRENCY_RE.fullmatch(cur):
            errs.append(f"currency {cur!r} is not a three-letter upper-case code")
        elif cur != "EUR" and cur not in rates:
            errs.append(f"currency {cur} has no rate in the rates file")
        if errs:
            problems.extend(f"{where}: {e}" for e in errs)
            continue
        invoices.append(Invoice(rec["invoice_id"], rec["customer"], amount, cur, due, paid))
    if problems:
        raise InputError(problems)
    return invoices


def late_fee_rate(due, today):
    days = (today - due).days
    if days <= 0:
        return Decimal(0)
    weeks = (days + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoices, rates, today):
    result = {}
    for inv in invoices:
        result.setdefault(inv.customer, Decimal("0.00"))
        if inv.paid_date is not None:
            continue
        total = inv.amount * (1 + late_fee_rate(inv.due_date, today))
        rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
        result[inv.customer] += (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return result


def parse_today(text):
    try:
        return parse_date(text, "--today")
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="outstanding.py")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", type=parse_today, default=None)
    args = ap.parse_args(argv)
    today = args.today if args.today is not None else date.today()
    try:
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
    except InputError as e:
        for p in e.problems:
            print(f"error: {p}", file=sys.stderr)
        return 2
    result = balances(invoices, rates, today)
    out = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
