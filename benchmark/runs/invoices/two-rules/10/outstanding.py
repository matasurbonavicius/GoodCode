#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed into typed values at the boundary; any invalid input
stops the program with an error message on stderr and exit status 1.
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
CENT = Decimal("0.01")
WEEKLY_FEE = Decimal("0.015")
MAX_FEE = Decimal("0.20")

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
AMOUNT_RE = re.compile(r"\d+\.\d{2}")
RATE_RE = re.compile(r"\d+(\.\d+)?")
CURRENCY_RE = re.compile(r"[A-Z]{3}")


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


def parse_date(text: str, what: str) -> date:
    if not DATE_RE.fullmatch(text):
        raise InputError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what}: {text!r} is not a real calendar date")


def parse_rates(path: str) -> dict:
    def no_dupes(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise InputError(f"{path}: duplicate currency {k!r}")
            d[k] = v
        return d

    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, object_pairs_hook=no_dupes)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object of currency -> rate")
    rates = {}
    for cur, val in raw.items():
        if not CURRENCY_RE.fullmatch(cur):
            raise InputError(f"{path}: invalid currency code {cur!r}")
        if cur == "EUR":
            raise InputError(f"{path}: EUR must not be listed")
        if not isinstance(val, str):
            raise InputError(f"{path}: rate for {cur} must be a string, got {val!r}")
        text = val.strip()
        if not RATE_RE.fullmatch(text):
            raise InputError(f"{path}: rate for {cur} is not a number: {val!r}")
        rate = Decimal(text)
        if rate <= 0:
            raise InputError(f"{path}: rate for {cur} must be positive, got {val!r}")
        rates[cur] = rate
    return rates


def parse_invoices(path: str, rates: dict) -> list:
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}")
    invoices = []
    seen = {}
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty")
            if [h.strip() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}")
            for row in reader:
                line = reader.line_num
                if not row:
                    continue  # blank line
                where = f"{path} line {line}"
                if len(row) != len(COLUMNS):
                    raise InputError(
                        f"{where}: expected {len(COLUMNS)} fields, got {len(row)}"
                    )
                inv = parse_row([c.strip() for c in row], where, rates)
                if inv.invoice_id in seen:
                    raise InputError(
                        f"{where}: duplicate invoice_id {inv.invoice_id!r} "
                        f"(first on line {seen[inv.invoice_id]})"
                    )
                seen[inv.invoice_id] = line
                invoices.append(inv)
        except (csv.Error, UnicodeDecodeError) as e:
            raise InputError(f"{path}: malformed CSV: {e}")
    return invoices


def parse_row(cells, where, rates) -> Invoice:
    inv_id, customer, amount_s, currency, due_s, paid_s = cells
    try:
        if not inv_id:
            raise InputError("invoice_id is empty")
        if not customer:
            raise InputError("customer is empty")
        if not AMOUNT_RE.fullmatch(amount_s):
            raise InputError(f"amount {amount_s!r} is not a number with two decimals")
        amount = Decimal(amount_s)
        if amount <= 0:
            raise InputError(f"amount must be positive, got {amount_s!r}")
        if currency != "EUR" and currency not in rates:
            raise InputError(f"no exchange rate for currency {currency!r}")
        due = parse_date(due_s, "due_date")
        paid = parse_date(paid_s, "paid_date") if paid_s else None
    except InputError as e:
        raise InputError(f"{where}: {e}")
    return Invoice(inv_id, customer, amount, currency, due, paid)


def late_fee(amount: Decimal, due: date, today: date) -> Decimal:
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return amount * min(WEEKLY_FEE * weeks, MAX_FEE)


def balances(invoices, rates, today: date) -> dict:
    result = {}
    with localcontext() as ctx:
        ctx.prec = 50
        for inv in invoices:
            result.setdefault(inv.customer, Decimal("0.00"))
            if inv.paid_date is not None:
                continue
            total = inv.amount + late_fee(inv.amount, inv.due_date, today)
            if inv.currency != "EUR":
                total *= rates[inv.currency]
            result[inv.customer] += total.quantize(CENT, rounding=ROUND_HALF_UP)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Outstanding balances per customer in EUR")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", help="YYYY-MM-DD (default: current date)")
    args = ap.parse_args(argv)
    try:
        today = parse_date(args.today, "--today") if args.today else date.today()
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
        for i, inv in enumerate(invoices):
            if inv.paid_date is not None and inv.paid_date > today:
                raise InputError(
                    f"invoice {inv.invoice_id}: paid_date {inv.paid_date} is after today ({today})"
                )
        out = balances(invoices, rates, today)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps({k: f"{out[k]:.2f}" for k in sorted(out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
