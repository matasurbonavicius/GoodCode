#!/usr/bin/env python3
"""Compute per-customer outstanding balances in EUR, including late fees."""

import argparse
import csv
import json
import re
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

REQUIRED_COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")
BASE_CURRENCY = "EUR"
WEEKLY_FEE_RATE = Decimal("0.015")
MAX_FEE_RATE = Decimal("0.20")
CENT = Decimal("0.01")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class DataError(Exception):
    """The input data is invalid; the message is shown to the user."""


def parse_date(value, what):
    value = value.strip()
    if not DATE_RE.fullmatch(value):
        raise DataError(f"{what}: invalid date {value!r}, expected YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DataError(f"{what}: invalid date {value!r}") from None


def parse_decimal(value, what, *, positive=True):
    text = value.strip() if isinstance(value, str) else value
    if not isinstance(text, str) or not text:
        raise DataError(f"{what}: missing or non-string number {value!r}")
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise DataError(f"{what}: invalid number {value!r}") from None
    if not number.is_finite() or (positive and number <= 0):
        raise DataError(f"{what}: number must be finite and positive, got {value!r}")
    return number


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except OSError as e:
        raise DataError(f"cannot read {path}: {e.strerror}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise DataError(f"{path}: expected a JSON object mapping currency to rate")

    rates = {}
    for code, value in raw.items():
        norm = code.strip().upper()
        if norm in rates:
            raise DataError(f"{path}: duplicate currency {norm!r}")
        rates[norm] = parse_decimal(value, f"{path}: rate for {code!r}")
    return rates


def late_fee_rate(due, today):
    """Fee as a fraction of the amount: 1.5% per started week late, capped at 20%."""
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE_RATE * weeks, MAX_FEE_RATE)


def compute_balances(rows, rates, today):
    balances = {}
    seen_ids = set()
    # Data starts on line 2 (line 1 is the header).
    for line, row in enumerate(rows, start=2):
        where = f"line {line}"
        invoice_id = (row["invoice_id"] or "").strip()
        if not invoice_id:
            raise DataError(f"{where}: missing invoice_id")
        if invoice_id in seen_ids:
            raise DataError(f"{where}: duplicate invoice_id {invoice_id!r}")
        seen_ids.add(invoice_id)
        where = f"line {line} ({invoice_id})"

        customer = (row["customer"] or "").strip()
        if not customer:
            raise DataError(f"{where}: missing customer")
        # Register the customer even if every invoice is paid.
        balances.setdefault(customer, Decimal(0))

        if (row["paid_date"] or "").strip():
            parse_date(row["paid_date"], f"{where}: paid_date")
            continue

        amount = parse_decimal(row["amount"] or "", f"{where}: amount")
        due = parse_date(row["due_date"] or "", f"{where}: due_date")
        currency = (row["currency"] or "").strip().upper()
        if currency == BASE_CURRENCY:
            rate = Decimal(1)
        elif currency in rates:
            rate = rates[currency]
        else:
            raise DataError(f"{where}: no exchange rate for currency {currency!r}")

        total = amount * (1 + late_fee_rate(due, today))
        balances[customer] += (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return balances


def load_invoices(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, skipinitialspace=True)
            if reader.fieldnames is None:
                raise DataError(f"{path}: file is empty")
            reader.fieldnames = [n.strip().lower() for n in reader.fieldnames]
            missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
            if missing:
                raise DataError(f"{path}: missing column(s): {', '.join(missing)}")
            rows = []
            for row in reader:
                if None in row:
                    raise DataError(f"{path}: line {reader.line_num}: too many fields")
                if not any((v or "").strip() for v in row.values()):
                    continue  # skip blank lines left by hand edits
                rows.append(row)
            return rows
    except OSError as e:
        raise DataError(f"cannot read {path}: {e.strerror}") from None
    except (csv.Error, UnicodeDecodeError) as e:
        raise DataError(f"{path}: invalid CSV: {e}") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument("--today", help="as-of date, YYYY-MM-DD (default: current date)")
    args = parser.parse_args(argv)

    try:
        today = parse_date(args.today, "--today") if args.today else date.today()
        rates = load_rates(args.rates)
        rows = load_invoices(args.invoices)
        balances = compute_balances(rows, rates, today)
    except DataError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
