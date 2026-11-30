#!/usr/bin/env python3
"""Outstanding balances per customer, in EUR.

usage: outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

All input is parsed into typed values at the boundary; any invalid input is
reported with its location and the program exits with status 2.
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
CENT = Decimal("0.01")
FEE_PER_WEEK = Decimal("1.5")
FEE_CAP = Decimal("20")

_AMOUNT_RE = re.compile(r"[0-9]+\.[0-9]{2}")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_CURRENCY_RE = re.compile(r"[A-Z]{3}")
_RATE_RE = re.compile(r"[0-9]+(\.[0-9]+)?")


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: date | None


def parse_date(text: str, what: str) -> date:
    if not _DATE_RE.fullmatch(text):
        raise InputError(f"{what}: {text!r} is not an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what}: {text!r} is not a real calendar date") from None


def parse_rates(path: str) -> dict[str, Decimal]:
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, parse_constant=_reject_constant, object_pairs_hook=_reject_dup_keys)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}") from None
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected a JSON object of currency -> rate")
    rates: dict[str, Decimal] = {}
    for code, value in raw.items():
        if not _CURRENCY_RE.fullmatch(code):
            raise InputError(f"{path}: invalid currency code {code!r}")
        if code == "EUR":
            raise InputError(f"{path}: EUR must not be listed")
        if not isinstance(value, str):
            raise InputError(f"{path}: rate for {code} must be a string, got {value!r}")
        if not _RATE_RE.fullmatch(value):
            raise InputError(f"{path}: rate for {code} is not a plain decimal: {value!r}")
        rate = Decimal(value)
        if rate <= 0:
            raise InputError(f"{path}: rate for {code} must be positive, got {value!r}")
        rates[code] = rate
    return rates


def _reject_constant(name: str):
    raise ValueError(f"non-finite number {name} not allowed")


def _reject_dup_keys(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"duplicate key {k!r}")
        d[k] = v
    return d


def parse_invoices(path: str, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}") from None
    errors: list[str] = []
    invoices: list[Invoice] = []
    seen: dict[str, int] = {}
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty")
            if [h.strip() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}")
            for row in reader:
                line = reader.line_num
                if not row:
                    continue  # blank line
                try:
                    inv = _parse_row(row, rates)
                    if inv.invoice_id in seen:
                        raise InputError(
                            f"invoice_id {inv.invoice_id!r} duplicates line {seen[inv.invoice_id]}"
                        )
                    seen[inv.invoice_id] = line
                    invoices.append(inv)
                except InputError as e:
                    errors.append(f"{path}:{line}: {e}")
        except (csv.Error, UnicodeDecodeError) as e:
            raise InputError(f"{path}: malformed CSV: {e}") from None
    if errors:
        raise InputError("\n".join(errors))
    return invoices


def _parse_row(row: list[str], rates: dict[str, Decimal]) -> Invoice:
    if len(row) != len(COLUMNS):
        raise InputError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    invoice_id, customer, amount_s, currency, due_s, paid_s = (c.strip() for c in row)
    if not invoice_id:
        raise InputError("invoice_id is empty")
    if not customer:
        raise InputError("customer is empty")
    if not _AMOUNT_RE.fullmatch(amount_s):
        raise InputError(f"amount {amount_s!r} is not a number with two decimals")
    try:
        amount = Decimal(amount_s)
    except InvalidOperation:
        raise InputError(f"amount {amount_s!r} is not a number") from None
    if amount <= 0:
        raise InputError(f"amount must be positive, got {amount_s!r}")
    if currency != "EUR" and currency not in rates:
        raise InputError(f"no exchange rate for currency {currency!r}")
    due = parse_date(due_s, "due_date")
    paid = parse_date(paid_s, "paid_date") if paid_s else None
    return Invoice(invoice_id, customer, amount, currency, due, paid)


def parse_today(text: str) -> date:
    try:
        return parse_date(text, "--today")
    except InputError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def fee_percent(due: date, today: date) -> Decimal:
    days_late = (today - due).days
    if days_late <= 0:
        return Decimal(0)
    weeks = (days_late + 6) // 7
    return min(FEE_PER_WEEK * weeks, FEE_CAP)


def balance_eur(inv: Invoice, today: date, rates: dict[str, Decimal]) -> Decimal:
    total = inv.amount + inv.amount * fee_percent(inv.due_date, today) / 100
    rate = Decimal(1) if inv.currency == "EUR" else rates[inv.currency]
    return (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="outstanding.py")
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", type=parse_today, default=None)
    args = ap.parse_args(argv)
    today = args.today or date.today()
    try:
        rates = parse_rates(args.rates)
        invoices = parse_invoices(args.invoices, rates)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    balances: dict[str, Decimal] = {}
    for inv in invoices:
        balances.setdefault(inv.customer, Decimal("0.00"))
        if inv.paid_date is None:
            balances[inv.customer] += balance_eur(inv, today, rates)
    out = {c: f"{balances[c]:.2f}" for c in sorted(balances)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
