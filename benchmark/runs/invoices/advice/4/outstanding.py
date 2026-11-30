#!/usr/bin/env python3
"""Compute per-customer outstanding balances in EUR, including late fees."""

import argparse
import csv
import json
import sys
from collections import OrderedDict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")
REQUIRED_COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")


class InputError(Exception):
    """Raised for malformed input data; reported to the user without a traceback."""


def parse_decimal(text, what):
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        raise InputError(f"{what}: invalid number {text!r}") from None
    if not value.is_finite():
        raise InputError(f"{what}: invalid number {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except (ValueError, AttributeError):
        raise InputError(f"{what}: invalid date {text!r} (expected YYYY-MM-DD)") from None


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise InputError(f"{path}: invalid JSON: {exc}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object mapping currency to rate")
    rates = {}
    for code, value in raw.items():
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise InputError(f"{path}: rate for {code!r} must be a string")
        rate = parse_decimal(str(value), f"{path}: rate for {code!r}")
        if rate <= 0:
            raise InputError(f"{path}: rate for {code!r} must be positive")
        rates[str(code).strip().upper()] = rate
    rates.setdefault("EUR", Decimal(1))
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def load_balances(path, rates, today):
    balances = {}
    seen_ids = set()
    try:
        fh = open(path, encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from None
    with fh:
        try:
            reader = csv.DictReader(fh)
            header = [(name or "").strip() for name in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                raise InputError(f"{path}: missing column(s): {', '.join(missing)}")
            reader.fieldnames = header

            for row in reader:
                line = reader.line_num
                where = f"{path}, line {line}"
                if None in row or None in row.values():
                    raise InputError(f"{where}: wrong number of fields")
                row = {k: v.strip() for k, v in row.items()}
                if not any(row.values()):
                    continue  # blank line

                invoice_id = row["invoice_id"]
                customer = row["customer"]
                if not invoice_id:
                    raise InputError(f"{where}: empty invoice_id")
                if not customer:
                    raise InputError(f"{where}: empty customer")
                if invoice_id in seen_ids:
                    raise InputError(f"{where}: duplicate invoice_id {invoice_id!r}")
                seen_ids.add(invoice_id)

                what = f"{where} ({invoice_id})"
                amount = parse_decimal(row["amount"], f"{what} amount")
                if amount <= 0:
                    raise InputError(f"{what}: amount must be positive")
                due = parse_date(row["due_date"], f"{what} due_date")
                paid = bool(row["paid_date"])
                if paid:
                    parse_date(row["paid_date"], f"{what} paid_date")

                balances.setdefault(customer, Decimal(0))
                if paid:
                    continue

                currency = row["currency"].upper()
                if currency not in rates:
                    raise InputError(f"{what}: no exchange rate for currency {currency!r}")
                total = amount + amount * late_fee_rate(due, today)
                balances[customer] += (total * rates[currency]).quantize(CENT, ROUND_HALF_UP)
        except csv.Error as exc:
            raise InputError(f"{path}: malformed CSV: {exc}") from None
        except UnicodeDecodeError as exc:
            raise InputError(f"{path}: not valid UTF-8: {exc}") from None
    return balances


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compute outstanding balances per customer in EUR.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument("--today", help="reference date, YYYY-MM-DD (default: current date)")
    args = parser.parse_args(argv)

    try:
        today = parse_date(args.today, "--today") if args.today else date.today()
        rates = load_rates(args.rates)
        balances = load_balances(args.invoices, rates, today)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    result = OrderedDict((c, f"{balances[c]:.2f}") for c in sorted(balances))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
