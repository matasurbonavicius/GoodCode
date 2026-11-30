#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR, including late fees."""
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
RATE_RE = re.compile(r"\d+(\.\d+)?")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")
CENT = Decimal("0.01")
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")


class InputError(Exception):
    pass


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
        raise InputError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what}: {text!r} is not a valid calendar date")


def parse_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except ValueError as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object mapping currency to rate")
    rates = {}
    for code, value in raw.items():
        if not CURRENCY_RE.fullmatch(code):
            raise InputError(f"{path}: invalid currency code {code!r}")
        if not isinstance(value, str):
            raise InputError(f"{path}: rate for {code} must be a string, got {value!r}")
        text = value.strip()
        if not RATE_RE.fullmatch(text):
            raise InputError(f"{path}: rate for {code} is not a plain decimal number: {value!r}")
        rate = Decimal(text)
        if rate <= 0:
            raise InputError(f"{path}: rate for {code} must be positive, got {value!r}")
        if code == "EUR" and rate != 1:
            raise InputError(f"{path}: EUR, if listed, must have rate 1, got {value!r}")
        rates[code] = rate
    rates.setdefault("EUR", Decimal(1))
    return rates


def parse_invoices(path, rates):
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    errors = []
    invoices = []
    seen = {}
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty")
            if [h.strip() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}")
            for row in reader:
                line = reader.line_num
                if not row:
                    continue  # blank line
                try:
                    inv = parse_row(row, rates)
                    if inv.invoice_id in seen:
                        raise InputError(f"duplicate invoice_id {inv.invoice_id!r} (first on line {seen[inv.invoice_id]})")
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
                except InputError as e:
                    errors.append(f"{path}:{line}: {e}")
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV near line {reader.line_num}: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return invoices


def parse_row(row, rates):
    if len(row) != len(COLUMNS):
        raise InputError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    invoice_id, customer, amount_s, currency, due_s, paid_s = (c.strip() for c in row)
    if not invoice_id:
        raise InputError("invoice_id is empty")
    if not customer:
        raise InputError(f"{invoice_id}: customer is empty")
    if not AMOUNT_RE.fullmatch(amount_s):
        raise InputError(f"{invoice_id}: amount {amount_s!r} must be a positive number with two decimals")
    amount = Decimal(amount_s)
    if amount <= 0:
        raise InputError(f"{invoice_id}: amount must be positive, got {amount_s!r}")
    if currency not in rates:
        raise InputError(f"{invoice_id}: no exchange rate for currency {currency!r}")
    due = parse_date(due_s, f"{invoice_id}: due_date")
    paid = parse_date(paid_s, f"{invoice_id}: paid_date") if paid_s else None
    return Invoice(invoice_id, customer, amount, currency, due, paid)


def late_fee(amount, due, today):
    days = (today - due).days
    if days <= 0:
        return Decimal(0)
    weeks = (days + 6) // 7
    return amount * min(FEE_PER_WEEK * weeks, FEE_CAP)


def balances(invoices, rates, today):
    result = {}
    for inv in invoices:
        result.setdefault(inv.customer, Decimal(0))
        if inv.paid_date is not None:
            continue
        total = inv.amount + late_fee(inv.amount, inv.due_date, today)
        eur = (total * rates[inv.currency]).quantize(CENT, rounding=ROUND_HALF_UP)
        result[inv.customer] += eur
    return result


def main(argv):
    ap = argparse.ArgumentParser(description="Outstanding balance per customer in EUR.")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", help="YYYY-MM-DD (default: current date)")
    args = ap.parse_args(argv)
    try:
        today = parse_date(args.today, "--today") if args.today is not None else date.today()
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
        for inv in invoices:
            if inv.paid_date is not None and inv.paid_date > today:
                raise InputError(f"{inv.invoice_id}: paid_date {inv.paid_date} is after today ({today})")
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    result = balances(invoices, rates, today)
    out = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
