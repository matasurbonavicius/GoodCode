#!/usr/bin/env python3
"""Outstanding balance per customer, in EUR, including late fees."""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")


def parse_date(text):
    return date.fromisoformat(text.strip())


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {code.strip().upper(): Decimal(value.strip()) for code, value in raw.items()}
    rates["EUR"] = Decimal(1)
    return rates


def balances(rows, rates, today):
    """Return {customer: Decimal balance in EUR} for the given invoice rows."""
    result = {}
    for row in rows:
        customer = row["customer"].strip()
        total = result.setdefault(customer, Decimal(0))
        if row["paid_date"].strip():
            continue
        amount = Decimal(row["amount"].strip())
        currency = row["currency"].strip().upper()
        if currency not in rates:
            raise ValueError(f"no rate for currency {currency!r}")
        fee_rate = late_fee_rate(parse_date(row["due_date"]), today)
        eur = (amount * (1 + fee_rate) * rates[currency]).quantize(CENT, ROUND_HALF_UP)
        result[customer] = total + eur
    return result


def read_invoices(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        for line, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            yield line, {k: (v or "") for k, v in row.items() if k}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    today = args.today or date.today()

    try:
        rates = load_rates(args.rates)
        total = {}
        for line, row in read_invoices(args.invoices):
            try:
                partial = balances([row], rates, today)
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit(f"{args.invoices}:{line}: invalid invoice ({e!r})")
            for customer, value in partial.items():
                total[customer] = total.get(customer, Decimal(0)) + value
    except (OSError, json.JSONDecodeError, InvalidOperation, AttributeError) as e:
        sys.exit(f"error: {e}")

    print(json.dumps({c: f"{total[c]:.2f}" for c in sorted(total)}))


if __name__ == "__main__":
    main()
