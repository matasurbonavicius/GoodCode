#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

Usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed at the boundary into typed values (Invoice, rates dict of
Decimal). Any invalid input is rejected with an error naming the file, line and
problem; nothing is defaulted or clamped.
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
AMOUNT_RE = re.compile(r"[0-9]+\.[0-9]{2}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")
RATE_RE = re.compile(r"[0-9]+(\.[0-9]+)?")

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: "date | None"


def parse_date(text, what):
    if not DATE_RE.fullmatch(text):
        raise ValueError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what}: {text!r} is not a real calendar date") from None


def parse_today(text):
    try:
        return parse_date(text, "--today")
    except ValueError as e:
        raise InputError(str(e)) from None


def parse_rates(path):
    def no_dupes(pairs):
        keys = [k for k, _ in pairs]
        for k in keys:
            if keys.count(k) > 1:
                raise InputError(f"{path}: duplicate currency {k!r}")
        return dict(pairs)

    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, object_pairs_hook=no_dupes,
                            parse_constant=lambda c: (_ for _ in ()).throw(
                                InputError(f"{path}: invalid constant {c}")))
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object mapping currency to rate")
    rates = {}
    for code, value in raw.items():
        if not CURRENCY_RE.fullmatch(code):
            raise InputError(f"{path}: bad currency code {code!r}")
        if code == "EUR":
            raise InputError(f"{path}: EUR must not be listed")
        if not isinstance(value, str):
            raise InputError(f"{path}: rate for {code} must be a string, got {value!r}")
        text = value.strip()
        if not RATE_RE.fullmatch(text):
            raise InputError(f"{path}: rate for {code} is not a plain decimal: {value!r}")
        rate = Decimal(text)
        if rate <= 0:
            raise InputError(f"{path}: rate for {code} must be positive, got {value!r}")
        rates[code] = rate
    return rates


def parse_invoice(row, rates):
    """Return an Invoice, or raise ValueError describing the first problem."""
    if None in row or any(v is None for v in row.values()):
        raise ValueError("wrong number of fields")
    f = {k: v.strip() for k, v in row.items()}
    if not f["invoice_id"]:
        raise ValueError("invoice_id is empty")
    if not f["customer"]:
        raise ValueError("customer is empty")
    if not AMOUNT_RE.fullmatch(f["amount"]):
        raise ValueError(f"amount {f['amount']!r} is not a number with two decimals")
    try:
        amount = Decimal(f["amount"])
    except InvalidOperation:
        raise ValueError(f"amount {f['amount']!r} is not a number") from None
    if amount <= 0:
        raise ValueError(f"amount must be positive, got {f['amount']!r}")
    currency = f["currency"]
    if currency != "EUR" and currency not in rates:
        raise ValueError(f"no rate for currency {currency!r}")
    due = parse_date(f["due_date"], "due_date")
    paid = parse_date(f["paid_date"], "paid_date") if f["paid_date"] else None
    return Invoice(f["invoice_id"], f["customer"], amount, currency, due, paid)


def parse_invoices(path, rates):
    try:
        fh = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    errors, invoices, seen = [], [], {}
    with fh:
        try:
            reader = csv.DictReader(fh, strict=True)
            header = [h.strip() for h in (reader.fieldnames or [])]
            if header != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}; got {','.join(header)}")
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                try:
                    inv = parse_invoice(row, rates)
                    if inv.invoice_id in seen:
                        raise ValueError(
                            f"duplicate invoice_id {inv.invoice_id!r} (first on line {seen[inv.invoice_id]})")
                except ValueError as e:
                    errors.append(f"{path}:{line}: {e}")
                    continue
                seen[inv.invoice_id] = line
                invoices.append(inv)
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}") from None
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}") from None
    if errors:
        raise InputError("\n".join(errors))
    return invoices


def late_fee(inv, today):
    days_late = (today - inv.due_date).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return inv.amount * min(FEE_PER_WEEK * weeks, FEE_CAP)


def eur_value(inv, today, rates):
    total = inv.amount + late_fee(inv, today)
    rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
    return (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def compute(invoices, rates, today):
    balances = {}
    for inv in invoices:
        balances.setdefault(inv.customer, Decimal("0.00"))
        if inv.paid_date is None:
            balances[inv.customer] += eur_value(inv, today, rates)
    return {c: f"{balances[c]:.2f}" for c in sorted(balances)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Outstanding balances per customer in EUR")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", help="YYYY-MM-DD (default: current date)")
    args = ap.parse_args(argv)
    try:
        today = parse_today(args.today) if args.today is not None else date.today()
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    json.dump(compute(invoices, rates, today), sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
