#!/usr/bin/env python3
"""Compute outstanding customer balances (in EUR) including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

REQUIRED_COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")
BASE_CURRENCY = "EUR"
WEEKLY_FEE_RATE = Decimal("0.015")
MAX_FEE_RATE = Decimal("0.20")
CENT = Decimal("0.01")


class DataError(Exception):
    """Raised when an input file contains invalid data."""


def parse_date(text, what):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise DataError(f"invalid {what} {text!r} (expected YYYY-MM-DD)") from None


def parse_decimal(text, what):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DataError(f"invalid {what} {text!r}") from None
    if not value.is_finite():
        raise DataError(f"invalid {what} {text!r}")
    return value


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except OSError as exc:
        raise DataError(f"cannot read {path}: {exc.strerror}") from None
    except ValueError as exc:
        raise DataError(f"{path}: invalid JSON: {exc}") from None
    if not isinstance(raw, dict):
        raise DataError(f"{path}: expected a JSON object mapping currency to rate")

    rates = {}
    for code, value in raw.items():
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise DataError(f"{path}: rate for {code!r} must be a string")
        rate = parse_decimal(str(value).strip(), f"rate for {code!r}")
        if rate <= 0:
            raise DataError(f"{path}: rate for {code!r} must be positive")
        rates[str(code).strip().upper()] = rate
    rates[BASE_CURRENCY] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    """Fee as a fraction of the invoice amount: 1.5% per started week, capped."""
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE_RATE * weeks, MAX_FEE_RATE)


def invoice_balance_eur(amount, currency, due, today, rates):
    rate = rates.get(currency)
    if rate is None:
        raise DataError(f"no exchange rate for currency {currency!r}")
    total = amount + amount * late_fee_rate(due, today)
    return (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_balances(invoices_path, rates, today):
    try:
        fh = open(invoices_path, newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise DataError(f"cannot read {invoices_path}: {exc.strerror}") from None

    balances = {}
    seen = set()
    errors = []
    with fh:
        reader = csv.DictReader(fh)
        header = [(name or "").strip().lower() for name in reader.fieldnames or []]
        reader.fieldnames = header
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise DataError(f"{invoices_path}: missing column(s): {', '.join(missing)}")

        for row in reader:
            line = reader.line_num
            try:
                if None in row or any(v is None for v in row.values()):
                    raise DataError("wrong number of fields")
                f = {k: v.strip() for k, v in row.items()}
                if not f["invoice_id"]:
                    raise DataError("empty invoice_id")
                if f["invoice_id"] in seen:
                    raise DataError(f"duplicate invoice_id {f['invoice_id']!r}")
                if not f["customer"]:
                    raise DataError("empty customer")
                amount = parse_decimal(f["amount"], "amount")
                if amount <= 0:
                    raise DataError(f"amount must be positive, got {f['amount']!r}")
                due = parse_date(f["due_date"], "due_date")
                paid = f["paid_date"]
                if paid:
                    parse_date(paid, "paid_date")
                currency = f["currency"].upper()
                if not currency:
                    raise DataError("empty currency")

                seen.add(f["invoice_id"])
                balances.setdefault(f["customer"], Decimal(0))
                if not paid:
                    balances[f["customer"]] += invoice_balance_eur(
                        amount, currency, due, today, rates
                    )
            except DataError as exc:
                errors.append(f"{invoices_path}:{line}: {exc}")

    if errors:
        raise DataError("\n".join(errors))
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
        balances = compute_balances(args.invoices, rates, today)
    except DataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    result = {name: f"{balances[name]:.2f}" for name in sorted(balances)}
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
