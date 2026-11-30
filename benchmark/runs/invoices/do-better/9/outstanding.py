#!/usr/bin/env python3
"""Outstanding balance per customer, in EUR, including late fees."""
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


def parse_amount(text):
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"invalid amount {text!r}") from None
    if not value.is_finite():
        raise ValueError(f"invalid amount {text!r}")
    return value


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f, parse_float=Decimal)
    rates = {code.strip().upper(): Decimal(str(rate).strip()) for code, rate in raw.items()}
    rates["EUR"] = Decimal(1)
    return rates


def late_fee_rate(due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoice_path, rates, today):
    totals = {}
    with open(invoice_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            line = f"invoice {row.get('invoice_id') or '?'}"
            try:
                customer = row["customer"]
                total = totals.setdefault(customer, Decimal(0))
                if row["paid_date"]:
                    continue
                amount = parse_amount(row["amount"])
                currency = row["currency"].upper()
                if currency not in rates:
                    raise ValueError(f"no rate for currency {currency!r}")
                gross = amount * (1 + late_fee_rate(parse_date(row["due_date"]), today))
                totals[customer] = total + (gross * rates[currency]).quantize(CENT, ROUND_HALF_UP)
            except (KeyError, ValueError) as e:
                raise ValueError(f"{line}: {e}") from None
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    try:
        totals = balances(args.invoices, load_rates(args.rates), args.today or date.today())
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
    print(json.dumps({c: f"{totals[c]:.2f}" for c in sorted(totals)}))


if __name__ == "__main__":
    main()
