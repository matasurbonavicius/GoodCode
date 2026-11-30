"""Outstanding balance in EUR per customer, from an invoice CSV and a rates file.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Optional

LATE_FEE_RATE_PER_WEEK = Decimal("0.015")
LATE_FEE_MAX_RATE = Decimal("0.20")
DAYS_PER_WEEK = 7
CENT = Decimal("0.01")

INVOICE_COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class InputError(Exception):
    """An input file has content that makes no sense. The message says where and why."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: Optional[date]


def main() -> int:
    args = parse_args()
    try:
        invoices = parse_invoices(args.invoices_path)
        rates = parse_rates(args.rates_path)
        balances = outstanding_balances(invoices, rates, args.today)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps({customer: str(balance) for customer, balance in sorted(balances.items())}))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outstanding balance in EUR per customer.")
    parser.add_argument("invoices_path")
    parser.add_argument("rates_path")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today(),
                        help="YYYY-MM-DD, the day lateness is measured on (default: current date)")
    return parser.parse_args()


# --- Decisions: values in, values out -------------------------------------------------

def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal(0) if invoice.paid_date else owed_in_eur(invoice, rates, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal(0)) + owed
    return {customer: balance.quantize(CENT) for customer, balance in balances.items()}


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    owed = invoice.amount + late_fee(invoice.amount, invoice.due_date, today)
    if invoice.currency == "EUR":
        rate = Decimal(1)
    elif invoice.currency in rates:
        rate = rates[invoice.currency]
    else:
        raise InputError(f"invoice {invoice.invoice_id}: no rate for currency {invoice.currency}")
    return (owed * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(amount: Decimal, due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    fee_rate = min(LATE_FEE_RATE_PER_WEEK * started_weeks, LATE_FEE_MAX_RATE)
    return amount * fee_rate


# --- Doors: files in, typed values out ------------------------------------------------

def parse_invoices(path: str) -> list[Invoice]:
    # utf-8-sig: spreadsheet exports put a byte-order mark before the first header.
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        header = [name.strip() for name in reader.fieldnames or []]
        if header != INVOICE_COLUMNS:
            raise InputError(f"{path}: columns are {header}, expected {INVOICE_COLUMNS}")
        reader.fieldnames = header
        invoices: list[Invoice] = []
        seen_ids: dict[str, int] = {}
        for row in reader:
            where = f"{path} line {reader.line_num}"
            invoice = parse_invoice(row, where)
            if invoice.invoice_id in seen_ids:
                raise InputError(
                    f"{where}: invoice_id {invoice.invoice_id!r} already used "
                    f"on line {seen_ids[invoice.invoice_id]}"
                )
            seen_ids[invoice.invoice_id] = reader.line_num
            invoices.append(invoice)
    return invoices


def parse_invoice(row: dict[str, Optional[str]], where: str) -> Invoice:
    if None in row:
        raise InputError(f"{where}: more fields than the {len(INVOICE_COLUMNS)} columns")
    fields = {name: (value or "").strip() for name, value in row.items()}
    for name in ("invoice_id", "customer", "currency"):
        if not fields[name]:
            raise InputError(f"{where}: {name} is empty")
    paid_date = parse_date(fields["paid_date"], "paid_date", where) if fields["paid_date"] else None
    return Invoice(
        invoice_id=fields["invoice_id"],
        customer=fields["customer"],
        amount=parse_decimal(fields["amount"], "amount", where, must_be_positive=True),
        currency=fields["currency"].upper(),
        due_date=parse_date(fields["due_date"], "due_date", where),
        paid_date=paid_date,
    )


def parse_rates(path: str) -> dict[str, Decimal]:
    with open(path, encoding="utf-8-sig") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")
    rates: dict[str, Decimal] = {}
    for currency, value in raw.items():
        code = currency.strip().upper()
        if code in rates:
            raise InputError(f"{path}: currency {code} is listed twice")
        if not isinstance(value, str):
            raise InputError(f"{path}: rate for {code} must be a string, got {value!r}")
        rates[code] = parse_decimal(value.strip(), f"rate for {code}", path, must_be_positive=True)
    return rates


def parse_decimal(text: str, name: str, where: str, *, must_be_positive: bool) -> Decimal:
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise InputError(f"{where}: {name} {text!r} is not a number") from None
    if not number.is_finite():
        raise InputError(f"{where}: {name} {text!r} is not a finite number")
    if must_be_positive and number <= 0:
        raise InputError(f"{where}: {name} is {text}, it must be above 0")
    return number


def parse_date(text: str, name: str, where: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{where}: {name} {text!r} is not a date like 2026-02-28") from None


if __name__ == "__main__":
    sys.exit(main())
