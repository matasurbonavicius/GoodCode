#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed at the boundary into typed values (Invoice, rate table,
date); anything invalid is reported with its location and the program exits
with status 2 without printing a result.
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
AMOUNT = re.compile(r"\d+\.\d{2}")
CURRENCY = re.compile(r"[A-Z]{3}")
RATE = re.compile(r"\d+(\.\d+)?")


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
    paid_date: "date | None"


def parse_date(text, what):
    if not ISO_DATE.fullmatch(text):
        raise ValueError(f"{what} {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what} {text!r} is not a real calendar date") from None


def parse_today(text):
    try:
        return parse_date(text, "--today")
    except ValueError as e:
        raise InputError([str(e)]) from None


def parse_rates(path):
    def no_dupes(pairs):
        keys = [k for k, _ in pairs]
        dup = sorted({k for k in keys if keys.count(k) > 1})
        if dup:
            raise ValueError(f"duplicate currency key(s): {', '.join(dup)}")
        return dict(pairs)

    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, object_pairs_hook=no_dupes,
                            parse_constant=lambda c: (_ for _ in ()).throw(
                                ValueError(f"invalid constant {c}")))
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror}"]) from None
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError([f"{path}: invalid JSON: {e}"]) from None
    if not isinstance(raw, dict):
        raise InputError([f"{path}: expected a JSON object mapping currency to rate"])
    rates, problems = {}, []
    for code, value in raw.items():
        if not CURRENCY.fullmatch(code):
            problems.append(f"{path}: currency code {code!r} must be 3 uppercase letters")
        elif code == "EUR":
            problems.append(f"{path}: EUR must not be listed")
        elif not isinstance(value, str):
            problems.append(f"{path}: rate for {code} must be a string, got {value!r}")
        elif not RATE.fullmatch(value.strip()):
            problems.append(f"{path}: rate for {code} {value!r} is not a positive decimal number")
        else:
            rate = Decimal(value.strip())
            if rate <= 0:
                problems.append(f"{path}: rate for {code} must be greater than zero, got {value!r}")
            else:
                rates[code] = rate
    if problems:
        raise InputError(problems)
    return rates


def parse_invoices(path, rates, today):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            try:
                header = next(reader)
            except StopIteration:
                raise InputError([f"{path}: file is empty (missing header)"]) from None
            header = [h.strip() for h in header]
            if header != COLUMNS:
                raise InputError([f"{path}: header must be {','.join(COLUMNS)}; got {','.join(header)}"])
            rows = [(reader.line_num, r) for r in reader]
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror}"]) from None
    except (csv.Error, UnicodeDecodeError) as e:
        raise InputError([f"{path}: invalid CSV: {e}"]) from None

    invoices, problems, first_seen = [], [], {}
    for line, row in rows:
        if not any(c.strip() for c in row):
            continue  # fully blank line
        where = f"{path}:{line}"
        if len(row) != len(COLUMNS):
            problems.append(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
            continue
        f = dict(zip(COLUMNS, (c.strip() for c in row)))
        errs = []
        for name in ("invoice_id", "customer"):
            if not f[name]:
                errs.append(f"{name} is empty")

        amount = None
        if not AMOUNT.fullmatch(f["amount"]):
            errs.append(f"amount {f['amount']!r} must be a positive number with two decimals")
        else:
            amount = Decimal(f["amount"])
            if amount <= 0:
                errs.append(f"amount {f['amount']!r} must be greater than zero")

        cur = f["currency"]
        if not cur:
            errs.append("currency is empty")
        elif cur != "EUR" and cur not in rates:
            errs.append(f"currency {cur!r} has no rate in the rates file")

        due = paid = None
        try:
            due = parse_date(f["due_date"], "due_date")
        except ValueError as e:
            errs.append(str(e))
        if f["paid_date"]:
            try:
                paid = parse_date(f["paid_date"], "paid_date")
                if paid > today:
                    errs.append(f"paid_date {f['paid_date']} is after today ({today})")
            except ValueError as e:
                errs.append(str(e))

        if f["invoice_id"]:
            if f["invoice_id"] in first_seen:
                errs.append(f"duplicate invoice_id {f['invoice_id']!r} (first on line {first_seen[f['invoice_id']]})")
            else:
                first_seen[f["invoice_id"]] = line

        if errs:
            problems.extend(f"{where}: {e}" for e in errs)
        else:
            invoices.append(Invoice(f["invoice_id"], f["customer"], amount, cur, due, paid))
    if problems:
        raise InputError(problems)
    return invoices


def late_fee(inv, today):
    days_late = (today - inv.due_date).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return inv.amount * min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoices, rates, today):
    result = {}
    for inv in invoices:
        result.setdefault(inv.customer, Decimal(0))
        if inv.paid_date is not None:
            continue
        total = inv.amount + late_fee(inv, today)
        eur = total * (1 if inv.currency == "EUR" else rates[inv.currency])
        result[inv.customer] += eur.quantize(CENT, rounding=ROUND_HALF_UP)
    return result


def main(argv):
    ap = argparse.ArgumentParser(prog="outstanding.py")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", help="YYYY-MM-DD (default: current date)")
    args = ap.parse_args(argv)
    try:
        today = parse_today(args.today) if args.today is not None else date.today()
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates, today)
    except InputError as e:
        for p in e.problems:
            print(f"error: {p}", file=sys.stderr)
        return 2
    result = balances(invoices, rates, today)
    out = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
