#!/usr/bin/env python3
"""Outstanding balance per customer, in EUR.

usage: outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed into typed values at the boundary (see parse_* functions).
Any invalid input is reported with its location and the program exits with
status 1 without printing a result.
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
BASE_CURRENCY = "EUR"
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")

AMOUNT_RE = re.compile(r"[0-9]+\.[0-9]{2}")
RATE_RE = re.compile(r"[0-9]+(\.[0-9]+)?")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: "date | None"


def parse_date(text: str, what: str) -> date:
    if not DATE_RE.fullmatch(text):
        raise ParseError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ParseError(f"{what}: {text!r} is not a real calendar date")


def parse_amount(text: str) -> Decimal:
    if not AMOUNT_RE.fullmatch(text):
        raise ParseError(f"amount: {text!r} is not a number with two decimals")
    value = Decimal(text)
    if value <= 0:
        raise ParseError(f"amount: {text!r} must be positive")
    return value


def parse_rates(path: str) -> dict:
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, parse_constant=_reject_constant)
    except OSError as e:
        raise ParseError(f"{path}: cannot read: {e.strerror or e}")
    except (ValueError, UnicodeDecodeError) as e:
        raise ParseError(f"{path}: invalid JSON: {e}")
    if not isinstance(raw, dict):
        raise ParseError(f"{path}: expected a JSON object mapping currency to rate")
    rates = {}
    for code, value in raw.items():
        where = f"{path}: rate for {code!r}"
        if not CURRENCY_RE.fullmatch(code):
            raise ParseError(f"{where}: not a three-letter uppercase currency code")
        if code == BASE_CURRENCY:
            raise ParseError(f"{where}: {BASE_CURRENCY} must not be listed")
        if not isinstance(value, str):
            raise ParseError(f"{where}: must be a string, got {json.dumps(value)}")
        if not RATE_RE.fullmatch(value):
            raise ParseError(f"{where}: {value!r} is not a decimal number")
        rate = Decimal(value)
        if rate <= 0:
            raise ParseError(f"{where}: {value!r} must be positive")
        rates[code] = rate
    return rates


def _reject_constant(name):
    raise ValueError(f"non-finite constant {name}")


def parse_invoices(path: str, rates: dict, today: date) -> list:
    errors = []
    invoices = []
    seen = {}
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise ParseError(f"{path}: cannot read: {e.strerror or e}")
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise ParseError(f"{path}: file is empty")
            if [h.strip() for h in header] != COLUMNS:
                raise ParseError(
                    f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}"
                )
            for row in reader:
                line = reader.line_num
                if not row:  # blank line
                    continue
                try:
                    inv = _parse_row(row, rates, today)
                    if inv.invoice_id in seen:
                        raise ParseError(
                            f"invoice_id {inv.invoice_id!r} duplicates line {seen[inv.invoice_id]}"
                        )
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
                except ParseError as e:
                    errors.append(f"{path}:{line}: {e}")
        except (csv.Error, UnicodeDecodeError) as e:
            raise ParseError(f"{path}: malformed CSV: {e}")
    if errors:
        raise ParseError("\n".join(errors))
    return invoices


def _parse_row(row: list, rates: dict, today: date) -> Invoice:
    if len(row) != len(COLUMNS):
        raise ParseError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    invoice_id, customer, amount, currency, due, paid = (c.strip() for c in row)
    if not invoice_id:
        raise ParseError("invoice_id is empty")
    if not customer:
        raise ParseError("customer is empty")
    if currency != BASE_CURRENCY and currency not in rates:
        raise ParseError(f"currency: {currency!r} is not EUR and has no rate")
    due_date = parse_date(due, "due_date")
    paid_date = parse_date(paid, "paid_date") if paid else None
    if paid_date is not None and paid_date > today:
        raise ParseError(f"paid_date: {paid} is after today ({today})")
    return Invoice(invoice_id, customer, parse_amount(amount), currency, due_date, paid_date)


def late_fee(amount: Decimal, due: date, today: date) -> Decimal:
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return amount * min(WEEKLY_FEE * weeks, MAX_FEE)


def balance_eur(inv: Invoice, rates: dict, today: date) -> Decimal:
    total = inv.amount + late_fee(inv.amount, inv.due_date, today)
    if inv.currency != BASE_CURRENCY:
        total *= rates[inv.currency]
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_today(text: str) -> date:
    try:
        return parse_date(text, "--today")
    except ParseError as e:
        raise argparse.ArgumentTypeError(str(e))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Outstanding balance per customer in EUR.")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", type=parse_today, default=None, metavar="YYYY-MM-DD")
    args = ap.parse_args(argv)
    today = args.today or date.today()

    try:
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates, today)
    except ParseError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    balances = {inv.customer: Decimal("0.00") for inv in invoices}
    for inv in invoices:
        if inv.paid_date is None:
            balances[inv.customer] += balance_eur(inv, rates, today)

    out = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
