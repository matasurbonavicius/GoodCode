#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

usage: outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed into typed values at the boundary; any invalid input is
reported with its location and the program exits with status 1 without output.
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
CENT = Decimal("0.01")
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_AMOUNT_RE = re.compile(r"\d+\.\d{2}")
_RATE_RE = re.compile(r"\d+(\.\d+)?")
_CURRENCY_RE = re.compile(r"[A-Z]{3}")


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: date | None


def parse_date(text: str, what: str) -> date:
    if not _DATE_RE.fullmatch(text):
        raise InputError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what}: {text!r} is not a real calendar date")


def parse_rates(path: str) -> dict[str, Decimal]:
    def no_dupes(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise InputError(f"{path}: duplicate currency {k!r}")
            d[k] = v
        return d

    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, object_pairs_hook=no_dupes)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except json.JSONDecodeError as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    except UnicodeDecodeError as e:
        raise InputError(f"{path}: not valid UTF-8: {e}")
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object mapping currency to rate")
    rates: dict[str, Decimal] = {}
    for cur, val in raw.items():
        if not _CURRENCY_RE.fullmatch(cur):
            raise InputError(f"{path}: {cur!r} is not a 3-letter uppercase currency code")
        if cur == "EUR":
            raise InputError(f"{path}: EUR must not be listed")
        if not isinstance(val, str):
            raise InputError(f"{path}: rate for {cur} must be a string, got {val!r}")
        text = val.strip()
        if not _RATE_RE.fullmatch(text):
            raise InputError(f"{path}: rate for {cur} {val!r} is not a plain decimal number")
        rate = Decimal(text)
        if rate <= 0:
            raise InputError(f"{path}: rate for {cur} must be positive, got {val!r}")
        rates[cur] = rate
    return rates


def parse_row(row: dict, line: int, rates: dict[str, Decimal]) -> Invoice:
    if None in row:
        raise InputError("too many fields")
    if any(v is None for v in row.values()):
        raise InputError("too few fields")
    invoice_id = row["invoice_id"].strip()
    if not invoice_id:
        raise InputError("invoice_id is empty")
    customer = row["customer"].strip()
    if not customer:
        raise InputError("customer is empty")
    amount_text = row["amount"].strip()
    if not _AMOUNT_RE.fullmatch(amount_text):
        raise InputError(f"amount {amount_text!r} is not a number with two decimals")
    amount = Decimal(amount_text)
    if amount <= 0:
        raise InputError(f"amount must be positive, got {amount_text!r}")
    currency = row["currency"].strip()
    if currency != "EUR" and currency not in rates:
        raise InputError(f"currency {currency!r} is not EUR and has no rate")
    due = parse_date(row["due_date"].strip(), "due_date")
    paid_text = row["paid_date"].strip()
    paid = parse_date(paid_text, "paid_date") if paid_text else None
    return Invoice(invoice_id, customer, amount, currency, due, paid)


def parse_invoices(path: str, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None:
                raise InputError(f"{path}: file is empty")
            header = [h.strip() for h in reader.fieldnames]
            if header != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}")
            reader.fieldnames = header
            invoices, errors, seen = [], [], {}
            for row in reader:
                line = reader.line_num
                try:
                    inv = parse_row(row, line, rates)
                    if inv.invoice_id in seen:
                        raise InputError(
                            f"duplicate invoice_id {inv.invoice_id!r} (first on line {seen[inv.invoice_id]})")
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
                except InputError as e:
                    errors.append(f"{path}:{line}: {e}")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except UnicodeDecodeError as e:
        raise InputError(f"{path}: not valid UTF-8: {e}")
    except csv.Error as e:
        raise InputError(f"{path}: malformed CSV: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return invoices


def late_fee(amount: Decimal, due: date, today: date) -> Decimal:
    days = (today - due).days
    if days <= 0:
        return Decimal(0)
    weeks = (days + 6) // 7
    return amount * min(FEE_PER_WEEK * weeks, FEE_CAP)


def balances(invoices: list[Invoice], rates: dict[str, Decimal], today: date) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for inv in invoices:
        totals.setdefault(inv.customer, Decimal("0.00"))
        if inv.paid_date is not None:
            continue
        total = inv.amount + late_fee(inv.amount, inv.due_date, today)
        rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
        totals[inv.customer] += (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return totals


def parse_today(text: str) -> date:
    try:
        return parse_date(text, "--today")
    except InputError as e:
        raise argparse.ArgumentTypeError(str(e))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Outstanding balances per customer in EUR.")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", type=parse_today, default=None)
    args = ap.parse_args(argv)
    today = args.today or date.today()
    try:
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    result = balances(invoices, rates, today)
    out = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
