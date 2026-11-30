#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR."""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")


def parse_decimal(text, what):
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"invalid {what}: {text!r}") from None
    if not value.is_finite():
        raise ValueError(f"invalid {what}: {text!r}")
    return value


def parse_date(text, what):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"invalid {what}: {text!r}") from None


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {code.strip().upper(): parse_decimal(rate, f"rate for {code}") for code, rate in raw.items()}
    rates["EUR"] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoices_path, rates, today):
    totals = {}
    with open(invoices_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not any(row.values()):
                continue
            customer = row["customer"]
            total = totals.setdefault(customer, Decimal(0))
            if row["paid_date"]:
                continue
            ident = row["invoice_id"]
            try:
                amount = parse_decimal(row["amount"], "amount")
                currency = row["currency"].upper()
                if currency not in rates:
                    raise ValueError(f"no rate for currency {row['currency']!r}")
                due = parse_date(row["due_date"], "due_date")
            except ValueError as e:
                raise ValueError(f"invoice {ident}: {e}") from None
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
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"error: {e!r}" if isinstance(e, KeyError) else f"error: {e}")
    print(json.dumps({c: f"{totals[c]:.2f}" for c in sorted(totals)}))


if __name__ == "__main__":
    main()
