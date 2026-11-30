#!/usr/bin/env python3
"""Compute per-customer outstanding balances in EUR, including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


class DataError(Exception):
    """Raised when the input files contain invalid data."""


def parse_decimal(text, what):
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation:
        raise DataError(f"{what}: invalid number {text!r}") from None
    if not value.is_finite():
        raise DataError(f"{what}: invalid number {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise DataError(f"{what}: invalid date {text!r}, expected YYYY-MM-DD") from None


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"cannot read rates file {path}: {e}") from None
    if not isinstance(raw, dict):
        raise DataError("rates file must contain a JSON object")
    rates = {}
    for code, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise DataError(f"rate for {code!r}: expected a string, got {value!r}")
        rate = parse_decimal(value, f"rate for {code!r}")
        if rate <= 0:
            raise DataError(f"rate for {code!r}: must be positive")
        rates[code.strip().upper()] = rate
    rates["EUR"] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def compute_balances(csv_path, rates, today):
    try:
        f = open(csv_path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise DataError(f"cannot read invoices file {csv_path}: {e}") from None
    balances = {}
    seen = set()
    with f:
        try:
            reader = csv.DictReader(f)
            if reader.fieldnames is None:
                raise DataError("invoices file is empty")
            reader.fieldnames = [(n or "").strip().lower() for n in reader.fieldnames]
            missing = [c for c in COLUMNS if c not in reader.fieldnames]
            if missing:
                raise DataError(f"invoices file is missing columns: {', '.join(missing)}")
            for row in reader:
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                where = f"line {reader.line_num}"
                if None in row or any(row[c] is None for c in COLUMNS):
                    raise DataError(f"{where}: wrong number of fields")
                _add_invoice(row, where, rates, today, balances, seen)
        except csv.Error as e:
            raise DataError(f"invoices file is malformed: {e}") from None
        except UnicodeDecodeError as e:
            raise DataError(f"invoices file is not valid UTF-8: {e}") from None
    return balances


def _add_invoice(row, where, rates, today, balances, seen):
    invoice_id = row["invoice_id"].strip()
    customer = row["customer"].strip()
    if not invoice_id:
        raise DataError(f"{where}: empty invoice_id")
    if invoice_id in seen:
        raise DataError(f"{where}: duplicate invoice_id {invoice_id!r}")
    seen.add(invoice_id)
    if not customer:
        raise DataError(f"{where} ({invoice_id}): empty customer")
    amount = parse_decimal(row["amount"], f"{where} ({invoice_id}) amount")
    if amount <= 0:
        raise DataError(f"{where} ({invoice_id}): amount must be positive")
    currency = row["currency"].strip().upper()
    due = parse_date(row["due_date"], f"{where} ({invoice_id}) due_date")
    paid_text = row["paid_date"].strip()
    if paid_text:
        parse_date(paid_text, f"{where} ({invoice_id}) paid_date")
        balances.setdefault(customer, Decimal(0))
        return
    if currency not in rates:
        raise DataError(f"{where} ({invoice_id}): no rate for currency {currency!r}")
    total = amount * (1 + late_fee_rate(due, today))
    eur = (total * rates[currency]).quantize(CENT, rounding=ROUND_HALF_UP)
    balances[customer] = balances.get(customer, Decimal(0)) + eur


def main(argv=None):
    parser = argparse.ArgumentParser(description="Outstanding balances per customer, in EUR.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument(
        "--today",
        type=lambda s: date.fromisoformat(s),
        default=None,
        help="reference date, YYYY-MM-DD (default: current date)",
    )
    args = parser.parse_args(argv)
    today = args.today or date.today()
    try:
        rates = load_rates(args.rates)
        balances = compute_balances(args.invoices, rates, today)
    except DataError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    json.dump(result, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
