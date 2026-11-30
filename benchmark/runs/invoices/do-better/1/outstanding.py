#!/usr/bin/env python3
"""Compute each customer's outstanding balance in EUR, including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FEE_PER_WEEK = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")


def parse_decimal(text, what):
    try:
        value = Decimal(str(text).strip())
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
    rates.setdefault("EUR", Decimal(1))
    return rates


def late_fee(amount, due, today):
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = -(-days_late // 7)
    return amount * min(FEE_PER_WEEK * weeks, MAX_FEE)


def balances(rows, rates, today):
    result = {}
    for row in rows:
        if not any((value or "").strip() for value in row.values()):
            continue  # blank line
        invoice = (row["invoice_id"] or "").strip()
        try:
            customer = row["customer"].strip()
            result.setdefault(customer, Decimal(0))
            if row["paid_date"].strip():
                continue
            amount = parse_decimal(row["amount"], "amount")
            currency = row["currency"].strip().upper()
            if currency not in rates:
                raise ValueError(f"no rate for currency {currency!r}")
            due = parse_date(row["due_date"], "due_date")
        except (AttributeError, ValueError) as e:
            raise ValueError(f"invoice {invoice or '?'}: {e}") from None
        eur = (amount + late_fee(amount, due, today)) * rates[currency]
        result[customer] += eur.quantize(CENT, rounding=ROUND_HALF_UP)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices")
    parser.add_argument("rates")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    today = args.today or date.today()

    try:
        rates = load_rates(args.rates)
        with open(args.invoices, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, skipinitialspace=True)
            reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
            result = balances(reader, rates, today)
    except (OSError, ValueError, KeyError, csv.Error) as e:
        sys.exit(f"error: {e!r}" if isinstance(e, KeyError) else f"error: {e}")

    print(json.dumps({c: f"{result[c]:.2f}" for c in sorted(result)}))


if __name__ == "__main__":
    main()
