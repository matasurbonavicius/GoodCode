#!/usr/bin/env python3
"""Compute outstanding balances (EUR) per customer, including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")
BASE_CURRENCY = "EUR"


class InputError(Exception):
    """Raised for invalid input data; the message is shown to the user."""


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise InputError(f"{what}: invalid date {text!r} (expected YYYY-MM-DD)") from None


def parse_decimal(text, what):
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise InputError(f"{what}: invalid number {text!r}") from None
    if not value.is_finite() or value <= 0:
        raise InputError(f"{what}: must be a positive finite number, got {text!r}")
    return value


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read rates file: {e.strerror or e}") from None
    except ValueError as e:
        raise InputError(f"rates file is not valid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError("rates file must contain a JSON object")

    rates = {}
    for code, value in raw.items():
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise InputError(f"rate for {code!r} must be a string, got {value!r}")
        rates[code.strip().upper()] = parse_decimal(str(value), f"rate for {code!r}")
    rates[BASE_CURRENCY] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def compute_balances(csv_path, rates, today):
    try:
        f = open(csv_path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read invoices file: {e.strerror or e}") from None

    balances = {}
    seen = set()
    with f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise InputError("invoices file is empty")
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        missing = [c for c in COLUMNS if c not in reader.fieldnames]
        if missing:
            raise InputError(f"invoices file is missing columns: {', '.join(missing)}")

        try:
            for row in reader:
                line = reader.line_num
                where = f"invoices line {line}"
                if None in row or None in row.values():
                    raise InputError(f"{where}: wrong number of fields")
                row = {k: v.strip() for k, v in row.items()}
                if not any(row.values()):
                    continue  # blank line

                invoice_id = row["invoice_id"]
                if not invoice_id:
                    raise InputError(f"{where}: empty invoice_id")
                if invoice_id in seen:
                    raise InputError(f"{where}: duplicate invoice_id {invoice_id!r}")
                seen.add(invoice_id)
                where = f"invoices line {line} ({invoice_id})"

                customer = row["customer"]
                if not customer:
                    raise InputError(f"{where}: empty customer")
                balances.setdefault(customer, Decimal(0))

                amount = parse_decimal(row["amount"], f"{where}: amount")
                due = parse_date(row["due_date"], f"{where}: due_date")
                if row["paid_date"]:
                    parse_date(row["paid_date"], f"{where}: paid_date")
                    continue  # paid: contributes nothing

                currency = row["currency"].upper()
                if currency not in rates:
                    raise InputError(f"{where}: no rate for currency {row['currency']!r}")

                total = amount + amount * late_fee_rate(due, today)
                eur = (total * rates[currency]).quantize(CENT, rounding=ROUND_HALF_UP)
                balances[customer] += eur
        except csv.Error as e:
            raise InputError(f"invoices file is malformed: {e}") from None
        except UnicodeDecodeError:
            raise InputError("invoices file is not valid UTF-8") from None
    return balances


def main(argv=None):
    parser = argparse.ArgumentParser(description="Outstanding balance per customer, in EUR.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument(
        "--today",
        type=lambda s: date.fromisoformat(s),
        default=None,
        metavar="YYYY-MM-DD",
        help="date to evaluate late fees at (default: current date)",
    )
    args = parser.parse_args(argv)
    today = args.today or date.today()

    try:
        rates = load_rates(args.rates)
        balances = compute_balances(args.invoices, rates, today)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
