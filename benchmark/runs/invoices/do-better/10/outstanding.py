#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR, including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")


def parse_date(text):
    return date.fromisoformat(text.strip())


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks_started = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks_started, MAX_FEE)


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    return {code.strip().upper(): Decimal(value.strip()) for code, value in raw.items()}


def balances(invoices_path, rates, today):
    result = {}
    with open(invoices_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        for row in reader:
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            where = f"invoice {row['invoice_id'] or '?'} (line {reader.line_num})"
            try:
                customer = row["customer"]
                balance = result.setdefault(customer, Decimal(0))
                if row["paid_date"]:
                    continue
                amount = Decimal(row["amount"])
                currency = row["currency"].upper()
                rate = Decimal(1) if currency == "EUR" else rates[currency]
                fee = late_fee_rate(parse_date(row["due_date"]), today)
                eur = (amount * (1 + fee) * rate).quantize(CENT, ROUND_HALF_UP)
            except KeyError as e:
                raise ValueError(f"{where}: no exchange rate or column {e}") from None
            except (InvalidOperation, ValueError) as e:
                raise ValueError(f"{where}: invalid value ({e})") from None
            result[customer] = balance + eur
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None,
                        help="YYYY-MM-DD (default: current date)")
    args = parser.parse_args()
    today = args.today or date.today()

    try:
        result = balances(args.invoices, load_rates(args.rates), today)
    except (OSError, ValueError, InvalidOperation, AttributeError) as e:
        sys.exit(f"error: {e}")

    out = {c: f"{result[c]:.2f}" for c in sorted(result)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
