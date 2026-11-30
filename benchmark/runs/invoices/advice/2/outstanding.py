#!/usr/bin/env python3
"""Compute per-customer outstanding balances (in EUR) including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
BASE_CURRENCY = "EUR"
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


class InputError(Exception):
    """Raised when an input file contains invalid data."""


def parse_decimal(text, what):
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        raise InputError(f"{what}: invalid number {text!r}") from None
    if not value.is_finite() or value <= 0:
        raise InputError(f"{what}: must be a positive finite number, got {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise InputError(f"{what}: invalid ISO date {text!r}") from None


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object")
    rates = {}
    for code, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise InputError(f"{path}: rate for {code!r} must be a string")
        key = code.strip().upper()
        if key in rates:
            raise InputError(f"{path}: duplicate currency {key}")
        rates[key] = parse_decimal(str(value), f"{path}: rate for {code!r}")
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def compute_balances(invoices_path, rates, today):
    balances = {}
    seen = set()
    try:
        f = open(invoices_path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {invoices_path}: {e.strerror}") from None
    with f:
        try:
            reader = csv.DictReader(f, skipinitialspace=True)
            header = [h.strip() for h in (reader.fieldnames or [])]
            missing = [c for c in COLUMNS if c not in header]
            if missing:
                raise InputError(f"{invoices_path}: missing columns: {', '.join(missing)}")
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                where = f"{invoices_path} line {line}"
                if None in row or None in row.values():
                    raise InputError(f"{where}: wrong number of fields")
                row = {k: v.strip() for k, v in row.items()}
                if not any(row.values()):
                    continue  # blank line
                inv_id = row["invoice_id"]
                if not inv_id:
                    raise InputError(f"{where}: empty invoice_id")
                if inv_id in seen:
                    raise InputError(f"{where}: duplicate invoice_id {inv_id!r}")
                seen.add(inv_id)
                customer = row["customer"]
                if not customer:
                    raise InputError(f"{where}: empty customer")
                balances.setdefault(customer, Decimal(0))

                amount = parse_decimal(row["amount"], f"{where}: amount")
                currency = row["currency"].upper()
                due = parse_date(row["due_date"], f"{where}: due_date")
                if row["paid_date"]:
                    parse_date(row["paid_date"], f"{where}: paid_date")
                    continue

                if currency == BASE_CURRENCY:
                    rate = Decimal(1)
                elif currency in rates:
                    rate = rates[currency]
                else:
                    raise InputError(f"{where}: no rate for currency {currency!r}")

                total = amount * (1 + late_fee_rate(due, today)) * rate
                balances[customer] += total.quantize(CENT, rounding=ROUND_HALF_UP)
        except csv.Error as e:
            raise InputError(f"{invoices_path}: malformed CSV: {e}") from None
        except UnicodeDecodeError:
            raise InputError(f"{invoices_path}: file is not valid UTF-8") from None
    return balances


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument("--today", help="reference date (YYYY-MM-DD), default: today")
    args = parser.parse_args(argv)

    try:
        today = parse_date(args.today, "--today") if args.today else date.today()
        rates = load_rates(args.rates)
        balances = compute_balances(args.invoices, rates, today)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c].quantize(CENT, rounding=ROUND_HALF_UP):.2f}" for c in sorted(balances)}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
