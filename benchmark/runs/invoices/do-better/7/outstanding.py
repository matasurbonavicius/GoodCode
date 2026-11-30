#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR."""

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")
COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class DataError(Exception):
    pass


def parse_decimal(text, what):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DataError(f"invalid {what}: {text!r}") from None
    if not value.is_finite():
        raise DataError(f"invalid {what}: {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise DataError(f"invalid {what}: {text!r}") from None


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {"EUR": Decimal(1)}
    for code, rate in raw.items():
        rates[code.strip().upper()] = parse_decimal(str(rate).strip(), f"rate for {code}")
    return rates


def late_fee(amount, due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(amount * WEEKLY_FEE * weeks, amount * MAX_FEE)


def balances(invoices_path, rates, today):
    result = defaultdict(Decimal)
    with open(invoices_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        missing = [c for c in COLUMNS if c not in reader.fieldnames]
        if missing:
            raise DataError(f"missing columns: {', '.join(missing)}")
        for row in reader:
            row = {k: (v or "").strip() for k, v in row.items() if k is not None}
            if not any(row.values()):
                continue
            invoice = row["invoice_id"]
            try:
                customer = row["customer"]
                if not customer:
                    raise DataError("missing customer")
                total = result[customer]  # a fully paid customer still appears
                if row["paid_date"]:
                    continue
                amount = parse_decimal(row["amount"], "amount")
                due = parse_date(row["due_date"], "due_date")
                currency = row["currency"].upper()
                if currency not in rates:
                    raise DataError(f"no rate for currency {row['currency']!r}")
                eur = (amount + late_fee(amount, due, today)) * rates[currency]
                result[customer] = total + eur.quantize(CENT, ROUND_HALF_UP)
            except DataError as e:
                raise DataError(f"invoice {invoice}: {e}") from None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    today = args.today or date.today()
    try:
        result = balances(args.invoices, load_rates(args.rates), today)
    except (DataError, OSError, ValueError) as e:
        sys.exit(f"error: {e}")
    output = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(output))


if __name__ == "__main__":
    main()
