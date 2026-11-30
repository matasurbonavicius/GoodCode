#!/usr/bin/env python3
"""Outstanding balances per customer in EUR. Strict input parsing: bad input is rejected, never defaulted."""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
AMOUNT_RE = re.compile(r"\d+\.\d{2}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CODE_RE = re.compile(r"[A-Z]{3}")
CENT = Decimal("0.01")
FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid: bool


def parse_date(text, what):
    if not DATE_RE.fullmatch(text):
        raise ValueError(f"{what} {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what} {text!r} is not a real calendar date") from None


def parse_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"invalid constant {c}")))
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}") from None
    except ValueError as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object mapping currency to rate")
    rates = {}
    for code, value in raw.items():
        if not CODE_RE.fullmatch(code):
            raise InputError(f"{path}: invalid currency code {code!r}")
        if code == "EUR":
            raise InputError(f"{path}: EUR must not be listed")
        if not isinstance(value, str):
            raise InputError(f"{path}: rate for {code} must be a string, got {value!r}")
        try:
            rate = Decimal(value.strip())
        except InvalidOperation:
            raise InputError(f"{path}: rate for {code} is not a number: {value!r}") from None
        if not rate.is_finite() or rate <= 0:
            raise InputError(f"{path}: rate for {code} must be finite and positive: {value!r}")
        rates[code] = rate
    return rates


def parse_row(row, rates):
    if None in row:
        raise ValueError("too many fields")
    if any(v is None for v in row.values()):
        raise ValueError("too few fields")
    f = {k: v.strip() for k, v in row.items()}
    if not f["invoice_id"]:
        raise ValueError("invoice_id is empty")
    if not f["customer"]:
        raise ValueError("customer is empty")
    if not AMOUNT_RE.fullmatch(f["amount"]):
        raise ValueError(f"amount {f['amount']!r} is not a number with two decimals")
    amount = Decimal(f["amount"])
    if amount <= 0:
        raise ValueError(f"amount {f['amount']!r} must be positive")
    cur = f["currency"]
    if cur != "EUR" and cur not in rates:
        raise ValueError(f"currency {cur!r} is unknown (no rate)")
    due = parse_date(f["due_date"], "due_date")
    if f["paid_date"]:
        parse_date(f["paid_date"], "paid_date")
    return Invoice(f["invoice_id"], f["customer"], amount, cur, due, bool(f["paid_date"]))


def parse_invoices(path, rates):
    try:
        fh = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}") from None
    errors, invoices, seen = [], [], {}
    with fh:
        try:
            reader = csv.DictReader(fh, restkey=None)
            if reader.fieldnames is None:
                raise InputError(f"{path}: file is empty")
            header = [h.strip() for h in reader.fieldnames]
            if header != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}; got {','.join(header)}")
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                try:
                    inv = parse_row(row, rates)
                    if inv.invoice_id in seen:
                        raise ValueError(f"duplicate invoice_id {inv.invoice_id!r} (first on line {seen[inv.invoice_id]})")
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
                except ValueError as e:
                    errors.append(f"{path}:{line}: {e}")
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}") from None
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}") from None
    if errors:
        raise InputError("\n".join(errors))
    return invoices


def to_eur_cents(inv, today, rates):
    days_late = (today - inv.due_date).days
    fee = Decimal(0)
    if days_late > 0:
        weeks = -(-days_late // 7)
        fee = inv.amount * min(FEE_PER_WEEK * weeks, FEE_CAP)
    total = inv.amount + fee
    rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
    return (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today")
    args = ap.parse_args(argv)
    try:
        today = date.today() if args.today is None else parse_date(args.today, "--today")
    except ValueError as e:
        ap.error(str(e))
    try:
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    balances = {}
    for inv in invoices:
        balances.setdefault(inv.customer, Decimal(0))
        if not inv.paid:
            balances[inv.customer] += to_eur_cents(inv, today, rates)
    out = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
