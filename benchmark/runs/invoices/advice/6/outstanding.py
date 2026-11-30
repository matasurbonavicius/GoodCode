#!/usr/bin/env python3
"""Compute per-customer outstanding balances in EUR, including late fees.

Usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]
"""

import argparse
import csv
import json
import re
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")
BASE_CURRENCY = "EUR"
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")
DAYS_PER_WEEK = 7

_DECIMAL_RE = re.compile(r"^\d+(\.\d+)?$")


class InputError(Exception):
    """Raised when the input data is invalid."""


def parse_decimal(text, what):
    text = (text or "").strip()
    if not _DECIMAL_RE.match(text):
        raise InputError(f"{what}: invalid number {text!r}")
    return Decimal(text)


def parse_date(text, what):
    text = (text or "").strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what}: invalid ISO date {text!r}") from None


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, parse_float=Decimal)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except (ValueError, RecursionError) as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object of currency -> rate")

    rates = {}
    for code, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
            raise InputError(f"{path}: rate for {code!r} must be a string")
        rate = parse_decimal(str(value), f"{path}: rate for {code!r}")
        if rate <= 0:
            raise InputError(f"{path}: rate for {code!r} must be positive")
        key = code.strip().upper()
        if key in rates:
            raise InputError(f"{path}: duplicate currency {key!r}")
        rates[key] = rate
    return rates


def late_fee_rate(due, today):
    """Fee as a fraction of the invoice amount (0 if not past due)."""
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = -(-days_late // DAYS_PER_WEEK)  # ceil: every started week counts
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def load_balances(path, rates, today):
    """Return {customer: Decimal balance in EUR}."""
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None

    balances = {}
    seen_ids = set()
    with f:
        try:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty")
            header = [h.strip().lower() for h in header]
            missing = [c for c in COLUMNS if c not in header]
            if missing:
                raise InputError(f"{path}: missing columns: {', '.join(missing)}")
            index = {c: header.index(c) for c in COLUMNS}

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                where = f"{path}, line {line}"
                if len(row) < len(header):
                    row = row + [""] * (len(header) - len(row))
                rec = {c: row[i].strip() for c, i in index.items()}

                try:
                    invoice_id = rec["invoice_id"]
                    if not invoice_id:
                        raise InputError("empty invoice_id")
                    if invoice_id in seen_ids:
                        raise InputError(f"duplicate invoice_id {invoice_id!r}")
                    seen_ids.add(invoice_id)

                    customer = rec["customer"]
                    if not customer:
                        raise InputError("empty customer")

                    amount = parse_decimal(rec["amount"], "amount")
                    if amount <= 0:
                        raise InputError("amount must be positive")
                    currency = rec["currency"].upper()
                    due = parse_date(rec["due_date"], "due_date")
                    paid = bool(rec["paid_date"])
                    if paid:
                        parse_date(rec["paid_date"], "paid_date")

                    balances.setdefault(customer, Decimal(0))
                    if paid:
                        continue

                    if currency == BASE_CURRENCY:
                        rate = Decimal(1)
                    elif currency in rates:
                        rate = rates[currency]
                    else:
                        raise InputError(f"no exchange rate for currency {currency!r}")

                    total = amount * (1 + late_fee_rate(due, today))
                    balances[customer] += (total * rate).quantize(
                        CENT, rounding=ROUND_HALF_UP
                    )
                except InputError as e:
                    raise InputError(f"{where}: {e}") from None
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}") from None
        except UnicodeDecodeError:
            raise InputError(f"{path}: file is not valid UTF-8") from None
    return balances


def cli_date(text):
    try:
        return parse_date(text, "--today")
    except InputError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Outstanding balances per customer.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="exchange rates JSON file")
    parser.add_argument(
        "--today",
        type=cli_date,
        default=None,
        help="reference date, YYYY-MM-DD (default: current date)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    today = args.today or date.today()
    try:
        rates = load_rates(args.rates)
        balances = load_balances(args.invoices, rates, today)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
