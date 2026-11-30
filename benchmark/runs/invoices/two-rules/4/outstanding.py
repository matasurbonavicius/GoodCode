#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

All external input (CSV, JSON, CLI) is parsed once, at the edge, into typed
values (Invoice, rates dict, date). Anything invalid is reported with its
location and the program exits with status 1; nothing is defaulted or clamped.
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
AMOUNT_RE = re.compile(r"\d+\.\d{2}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")
RATE_RE = re.compile(r"\d+(\.\d+)?")
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


class InputError(Exception):
    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: "date | None"


def parse_date(text, what):
    if not DATE_RE.fullmatch(text):
        raise ValueError(f"{what} {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what} {text!r} is not a real calendar date")


def parse_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, parse_constant=_reject_constant, object_pairs_hook=_no_dup_keys)
    except (OSError, ValueError) as e:
        raise InputError([f"{path}: cannot read rates: {e}"])
    if not isinstance(raw, dict):
        raise InputError([f"{path}: expected a JSON object mapping currency to rate"])
    errors, rates = [], {}
    for code, value in raw.items():
        if not CURRENCY_RE.fullmatch(code):
            errors.append(f"{path}: invalid currency code {code!r}")
            continue
        if code == "EUR":
            errors.append(f"{path}: EUR must not be listed")
            continue
        if not isinstance(value, str) or not RATE_RE.fullmatch(value.strip()):
            errors.append(f"{path}: rate for {code} must be a positive decimal string, got {value!r}")
            continue
        rate = Decimal(value.strip())
        if rate <= 0:
            errors.append(f"{path}: rate for {code} must be positive, got {value!r}")
            continue
        rates[code] = rate
    if errors:
        raise InputError(errors)
    return rates


def _reject_constant(name):
    raise ValueError(f"non-finite number {name} not allowed")


def _no_dup_keys(pairs):
    keys = [k for k, _ in pairs]
    dups = {k for k in keys if keys.count(k) > 1}
    if dups:
        raise ValueError(f"duplicate keys {sorted(dups)}")
    return dict(pairs)


def parse_invoices(path, rates, today):
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError([f"{path}: cannot read invoices: {e}"])
    errors, invoices, seen = [], [], {}
    with f:
        reader = csv.reader(f, strict=True)
        try:
            header = next(reader, None)
            if header is None:
                raise InputError([f"{path}: file is empty (missing header)"])
            if [h.strip() for h in header] != COLUMNS:
                raise InputError([f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}"])
            for row in reader:
                line = reader.line_num
                if not row:
                    continue
                where = f"{path}:{line}"
                if len(row) != len(COLUMNS):
                    errors.append(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
                    continue
                inv = parse_invoice([c.strip() for c in row], where, rates, today, seen, errors)
                if inv:
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
        except csv.Error as e:
            errors.append(f"{path}:{reader.line_num}: malformed CSV: {e}")
        except UnicodeDecodeError as e:
            errors.append(f"{path}: not valid UTF-8: {e}")
    if errors:
        raise InputError(errors)
    return invoices


def parse_invoice(cells, where, rates, today, seen, errors):
    iid, customer, amount_s, currency, due_s, paid_s = cells
    problems = []
    if not iid:
        problems.append("invoice_id is empty")
    elif iid in seen:
        problems.append(f"duplicate invoice_id {iid!r} (first on line {seen[iid]})")
    if not customer:
        problems.append("customer is empty")
    amount = due = paid = None
    if not AMOUNT_RE.fullmatch(amount_s):
        problems.append(f"amount {amount_s!r} must be a number with two decimals")
    else:
        amount = Decimal(amount_s)
        if amount <= 0:
            problems.append(f"amount {amount_s!r} must be positive")
    if not CURRENCY_RE.fullmatch(currency):
        problems.append(f"currency {currency!r} is not a 3-letter uppercase code")
    elif currency != "EUR" and currency not in rates:
        problems.append(f"no rate for currency {currency!r}")
    try:
        due = parse_date(due_s, "due_date")
    except ValueError as e:
        problems.append(str(e))
    if paid_s:
        try:
            paid = parse_date(paid_s, "paid_date")
            if paid > today:
                problems.append(f"paid_date {paid_s} is after today ({today})")
        except ValueError as e:
            problems.append(str(e))
    if problems:
        errors.extend(f"{where}: {p}" for p in problems)
        return None
    return Invoice(iid, customer, amount, currency, due, paid)


def late_fee(amount, due, today):
    days = (today - due).days
    if days <= 0:
        return Decimal(0)
    weeks = (days + 6) // 7
    return amount * min(FEE_PER_WEEK * weeks, FEE_CAP)


def balances(invoices, rates, today):
    out = {}
    for inv in invoices:
        out.setdefault(inv.customer, Decimal("0.00"))
        if inv.paid_date is not None:
            continue
        total = inv.amount + late_fee(inv.amount, inv.due_date, today)
        rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
        out[inv.customer] += (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today")
    args = ap.parse_args(argv)
    try:
        if args.today is None:
            today = date.today()
        else:
            try:
                today = parse_date(args.today, "--today")
            except ValueError as e:
                raise InputError([str(e)])
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates, today)
    except InputError as e:
        for line in e.errors:
            print(f"error: {line}", file=sys.stderr)
        return 1
    result = balances(invoices, rates, today)
    print(json.dumps({c: f"{result[c]:.2f}" for c in sorted(result)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
