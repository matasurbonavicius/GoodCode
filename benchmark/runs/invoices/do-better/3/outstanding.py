#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR, including late fees."""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


def parse_date(text):
    return date.fromisoformat(text.strip())


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks_started = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks_started, FEE_CAP)


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {code.strip().upper(): Decimal(str(value).strip()) for code, value in raw.items()}
    rates["EUR"] = Decimal(1)
    return rates


def balances(invoices_path, rates, today):
    totals = {}
    with open(invoices_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            invoice_id = row["invoice_id"]
            try:
                customer = row["customer"]
                totals.setdefault(customer, Decimal(0))
                if row["paid_date"]:
                    continue
                amount = Decimal(row["amount"])
                rate = rates[row["currency"].upper()]
                fee_rate = late_fee_rate(parse_date(row["due_date"]), today)
            except (KeyError, ValueError, InvalidOperation) as e:
                raise ValueError(f"invoice {invoice_id}: invalid data ({e!r})") from e
            totals[customer] += (amount * (1 + fee_rate) * rate).quantize(CENT, ROUND_HALF_UP)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()

    try:
        totals = balances(args.invoices, load_rates(args.rates), args.today or date.today())
    except (OSError, ValueError, InvalidOperation) as e:
        sys.exit(f"error: {e}")

    result = {c: f"{totals[c]:.2f}" for c in sorted(totals)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
