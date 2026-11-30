#!/usr/bin/env python3
"""Compute per-customer outstanding balances (EUR) including late fees."""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

REQUIRED_COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")
BASE_CURRENCY = "EUR"
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")
CENT = Decimal("0.01")


class InputError(Exception):
    """Raised for invalid input data; message is shown to the user."""


def parse_date(text, what):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"invalid {what} {text!r} (expected YYYY-MM-DD)") from None


def parse_decimal(text, what):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise InputError(f"invalid {what} {text!r}") from None
    if not value.is_finite():
        raise InputError(f"invalid {what} {text!r}")
    return value


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read rates file: {e.strerror or e}") from None
    except ValueError as e:
        raise InputError(f"rates file is not valid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError("rates file must be a JSON object")

    rates = {}
    for code, value in raw.items():
        code_norm = str(code).strip().upper()
        if code_norm in rates:
            raise InputError(f"duplicate rate for currency {code_norm}")
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise InputError(f"rate for {code} must be a string")
        rate = parse_decimal(str(value).strip(), f"rate for {code}")
        if rate <= 0:
            raise InputError(f"rate for {code} must be positive")
        rates[code_norm] = rate
    return rates


def late_fee_rate(due, today):
    """Fee as a fraction of the invoice amount."""
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(WEEKLY_FEE * weeks, MAX_FEE)


def invoice_eur(amount, currency, due, today, rates):
    total = amount * (1 + late_fee_rate(due, today))
    if currency != BASE_CURRENCY:
        total *= rates[currency]
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def compute_balances(invoices_path, rates, today):
    try:
        f = open(invoices_path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read invoices file: {e.strerror or e}") from None

    balances = {}
    seen_ids = set()
    errors = []
    with f:
        try:
            reader = csv.DictReader(f)
            header = [(h or "").strip() for h in (reader.fieldnames or [])]
            reader.fieldnames = header
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                raise InputError("invoices file is missing column(s): " + ", ".join(missing))

            for row in reader:
                line = reader.line_num
                # Skip fully blank lines (e.g. trailing rows added by hand).
                if not any((v or "").strip() for v in row.values() if not isinstance(v, list)):
                    continue
                try:
                    _process_row(row, today, rates, balances, seen_ids)
                except InputError as e:
                    errors.append(f"line {line}: {e}")
        except csv.Error as e:
            raise InputError(f"invoices file is malformed: {e}") from None
        except UnicodeDecodeError:
            raise InputError("invoices file is not valid UTF-8") from None

    if errors:
        raise InputError("invalid invoice data:\n  " + "\n  ".join(errors))
    return balances


def _process_row(row, today, rates, balances, seen_ids):
    if None in row or any(v is None for v in row.values()):
        raise InputError("wrong number of fields")
    get = lambda k: row[k].strip()

    invoice_id = get("invoice_id")
    customer = get("customer")
    if not invoice_id:
        raise InputError("empty invoice_id")
    if not customer:
        raise InputError(f"{invoice_id}: empty customer")
    if invoice_id in seen_ids:
        raise InputError(f"duplicate invoice_id {invoice_id}")
    seen_ids.add(invoice_id)

    try:
        amount = parse_decimal(get("amount"), "amount")
        if amount <= 0:
            raise InputError(f"amount must be positive, got {get('amount')!r}")
        currency = get("currency").upper()
        if currency != BASE_CURRENCY and currency not in rates:
            raise InputError(f"no exchange rate for currency {get('currency')!r}")
        due = parse_date(get("due_date"), "due_date")
        paid_text = get("paid_date")
        paid = parse_date(paid_text, "paid_date") if paid_text else None
    except InputError as e:
        raise InputError(f"{invoice_id}: {e}") from None

    # Every customer is listed, even when all their invoices are paid.
    balances.setdefault(customer, Decimal("0.00"))
    if paid is None:
        balances[customer] += invoice_eur(amount, currency, due, today, rates)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Outstanding balance per customer, in EUR.")
    parser.add_argument("invoices", help="invoices CSV file")
    parser.add_argument("rates", help="rates JSON file")
    parser.add_argument(
        "--today",
        type=lambda s: parse_date(s, "date"),
        default=None,
        help="reference date, YYYY-MM-DD (default: current date)",
    )
    try:
        args = parser.parse_args(argv)
    except InputError as e:
        parser.error(str(e))

    today = args.today or date.today()
    try:
        rates = load_rates(args.rates)
        balances = compute_balances(args.invoices, rates, today)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    result = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
