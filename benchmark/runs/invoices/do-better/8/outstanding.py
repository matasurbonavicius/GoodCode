#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR, including late fees."""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")
COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")


class DataError(Exception):
    pass


def parse_decimal(text, what):
    try:
        value = Decimal(text.strip().replace(",", ""))
    except InvalidOperation:
        raise DataError(f"invalid {what}: {text!r}") from None
    if not value.is_finite():
        raise DataError(f"invalid {what}: {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise DataError(f"invalid {what}: {text!r}") from None


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    return {code.strip().upper(): parse_decimal(str(v), f"rate for {code}") for code, v in raw.items()}


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = -(-days_late // 7)
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoices_path, rates, today):
    rates = {**rates, "EUR": Decimal(1)}
    totals = {}
    with open(invoices_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        missing = set(COLUMNS) - set(reader.fieldnames)
        if missing:
            raise DataError(f"missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            if not any((v or "").strip() for v in row.values()):
                continue
            row = {k: (v or "").strip() for k, v in row.items() if k}
            customer = row["customer"]
            total = totals.setdefault(customer, Decimal(0))
            if row["paid_date"]:
                continue
            where = f"invoice {row['invoice_id']}"
            try:
                amount = parse_decimal(row["amount"], "amount")
                due = parse_date(row["due_date"], "due_date")
                currency = row["currency"].upper()
                if currency not in rates:
                    raise DataError(f"no rate for currency {row['currency']!r}")
            except DataError as e:
                raise DataError(f"{where}: {e}") from None
            gross = amount * (1 + late_fee_rate(due, today))
            totals[customer] = total + (gross * rates[currency]).quantize(CENT, ROUND_HALF_UP)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    try:
        totals = balances(args.invoices, load_rates(args.rates), args.today or date.today())
    except (DataError, OSError, json.JSONDecodeError, AttributeError) as e:
        sys.exit(f"error: {e}")
    print(json.dumps({c: f"{totals[c]:.2f}" for c in sorted(totals)}))


if __name__ == "__main__":
    main()
