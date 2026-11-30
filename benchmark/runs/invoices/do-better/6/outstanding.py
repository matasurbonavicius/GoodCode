#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR, including late fees."""
import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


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


def late_fee(amount, due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks_started = (days_late + 6) // 7
    return amount * min(FEE_PER_WEEK * weeks_started, FEE_CAP)


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {"EUR": Decimal(1)}
    for code, value in raw.items():
        rates[code.strip().upper()] = parse_decimal(str(value), f"rate for {code}")
    return rates


def balances(path, rates, today):
    totals = defaultdict(Decimal)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        for row in reader:
            if not any((v or "").strip() for v in row.values()):
                continue  # blank line
            invoice = (row["invoice_id"] or "").strip()
            try:
                customer = row["customer"].strip()
                totals[customer] += Decimal(0)  # paid-only customers still appear
                if (row["paid_date"] or "").strip():
                    continue
                amount = parse_decimal(row["amount"], "amount")
                currency = row["currency"].strip().upper()
                if currency not in rates:
                    raise DataError(f"no rate for currency {currency!r}")
                due = parse_date(row["due_date"], "due_date")
                total = (amount + late_fee(amount, due, today)) * rates[currency]
                totals[customer] += total.quantize(CENT, ROUND_HALF_UP)
            except (DataError, KeyError, AttributeError) as e:
                raise DataError(f"invoice {invoice or '?'}: {e}") from None
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    try:
        totals = balances(args.invoices, load_rates(args.rates), args.today)
    except (DataError, OSError, json.JSONDecodeError, AttributeError) as e:
        sys.exit(f"error: {e}")
    print(json.dumps({c: f"{totals[c]:.2f}" for c in sorted(totals)}))


if __name__ == "__main__":
    main()
