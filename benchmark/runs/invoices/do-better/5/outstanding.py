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


def parse_date(text):
    return date.fromisoformat(text.strip())


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {code.strip().upper(): Decimal(str(value).strip()) for code, value in raw.items()}
    rates["EUR"] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def outstanding(invoices_path, rates, today):
    balances = {}
    with open(invoices_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            where = f"invoice {row.get('invoice_id') or '?'}"
            customer = row["customer"]
            balance = balances.setdefault(customer, Decimal(0))
            if row["paid_date"]:
                continue
            try:
                amount = Decimal(row["amount"])
                due = parse_date(row["due_date"])
                rate = rates[row["currency"].upper()]
            except KeyError as e:
                raise ValueError(f"{where}: unknown currency or missing column {e}") from None
            except (InvalidOperation, ValueError) as e:
                raise ValueError(f"{where}: {e}") from None
            total = amount * (1 + late_fee_rate(due, today)) * rate
            balances[customer] = balance + total.quantize(CENT, ROUND_HALF_UP)
    return balances


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    try:
        balances = outstanding(args.invoices, load_rates(args.rates), args.today or date.today())
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
