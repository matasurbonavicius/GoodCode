#!/usr/bin/env python3
"""Compute outstanding balances (amount + late fee, in EUR) per customer."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


class DataError(Exception):
    """Raised for invalid input data."""


def parse_date(text, what):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise DataError(f"{what}: invalid ISO date {text!r}") from None


def parse_decimal(text, what):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DataError(f"{what}: invalid number {text!r}") from None
    if not value.is_finite():
        raise DataError(f"{what}: invalid number {text!r}")
    return value


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        raise DataError(f"cannot read rates file {path}: {e}") from None
    if not isinstance(raw, dict):
        raise DataError("rates file must be a JSON object")
    rates = {}
    for code, value in raw.items():
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise DataError(f"rate for {code!r} must be a string")
        rate = parse_decimal(str(value).strip(), f"rate for {code!r}")
        if rate <= 0:
            raise DataError(f"rate for {code!r} must be positive")
        rates[code.strip().upper()] = rate
    rates.setdefault("EUR", Decimal(1))
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def compute(invoices_path, rates, today):
    try:
        f = open(invoices_path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise DataError(f"cannot read invoices file {invoices_path}: {e}") from None

    balances = {}
    errors = []
    seen = set()
    with f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in COLUMNS if c not in header]
        if missing:
            raise DataError(f"invoices file is missing columns: {', '.join(missing)}")
        reader.fieldnames = header

        for row in reader:
            line = reader.line_num
            if None in row or None in row.values():
                errors.append(f"line {line}: wrong number of fields")
                continue
            row = {k: v.strip() for k, v in row.items()}
            if not any(row.values()):
                continue  # blank line
            try:
                invoice_id = row["invoice_id"]
                if not invoice_id:
                    raise DataError("empty invoice_id")
                if invoice_id in seen:
                    raise DataError(f"duplicate invoice_id {invoice_id!r}")
                seen.add(invoice_id)
                customer = row["customer"]
                if not customer:
                    raise DataError("empty customer")
                amount = parse_decimal(row["amount"], "amount")
                if amount <= 0:
                    raise DataError(f"amount must be positive, got {row['amount']!r}")
                due = parse_date(row["due_date"], "due_date")
                paid = bool(row["paid_date"])
                if paid:
                    parse_date(row["paid_date"], "paid_date")
                balances.setdefault(customer, Decimal(0))
                if paid:
                    continue
                currency = row["currency"].upper()
                if currency not in rates:
                    raise DataError(f"no rate for currency {row['currency']!r}")
                total = amount * (1 + late_fee_rate(due, today)) * rates[currency]
                balances[customer] += total.quantize(CENT, rounding=ROUND_HALF_UP)
            except DataError as e:
                errors.append(f"line {line} ({row.get('invoice_id') or '?'}): {e}")

    if errors:
        raise DataError("\n".join(errors))
    return balances


def main(argv=None):
    parser = argparse.ArgumentParser(description="Outstanding balances per customer, in EUR.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument("--today", type=date.fromisoformat, default=None,
                        metavar="YYYY-MM-DD", help="reference date (default: current date)")
    args = parser.parse_args(argv)
    today = args.today or date.today()

    try:
        balances = compute(args.invoices, load_rates(args.rates), today)
    except DataError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
