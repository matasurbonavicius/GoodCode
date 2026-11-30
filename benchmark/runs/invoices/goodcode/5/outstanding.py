"""Outstanding balance in EUR per customer, from an invoice CSV and a rates file.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]
"""

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")
DAYS_PER_WEEK = 7

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
AMOUNT_FORMAT = re.compile(r"\d+\.\d{2}")


class InputError(Exception):
    """An input file is not usable. The message says which file, line and value."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: date | None


def main() -> int:
    args = parse_args()
    try:
        rates = read_rates(args.rates_path)
        invoices = read_invoices(args.invoices_path, rates)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    balances = outstanding_balances(invoices, rates, args.today)
    print(json.dumps({customer: f"{balances[customer]:.2f}" for customer in sorted(balances)}))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("invoices_path")
    parser.add_argument("rates_path")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    return parser.parse_args()


# --- Logic: values in, values out -------------------------------------------


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal(0) if invoice.paid_date else owed_in_eur(invoice, rates, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal(0)) + owed
    return balances


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    """Amount plus late fee in EUR, rounded to cents before it is summed."""
    with_fee = invoice.amount * (1 + late_fee_fraction(invoice.due_date, today))
    in_eur = with_fee * rates.get(invoice.currency, Decimal(1))
    return in_eur.quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee_fraction(due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# --- Doors: raw files in, typed values or InputError out --------------------


def read_rates(path: str) -> dict[str, Decimal]:
    with open(path, encoding="utf-8-sig") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")
    return {code: parse_rate(path, code, value) for code, value in raw.items()}


def parse_rate(path: str, code: str, value: object) -> Decimal:
    if not isinstance(value, str):
        raise InputError(f"{path}: rate for {code} is {value!r}; it must be a string like \"0.92\"")
    try:
        rate = Decimal(value.strip())
    except InvalidOperation:
        raise InputError(f"{path}: rate for {code} is {value!r}; it is not a number") from None
    if not rate.is_finite() or rate <= 0:
        raise InputError(f"{path}: rate for {code} is {value!r}; it must be above 0")
    return rate


def read_invoices(path: str, rates: dict[str, Decimal]) -> list[Invoice]:
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    if not rows or [name.strip() for name in rows[0]] != COLUMNS:
        raise InputError(f"{path}: line 1: header must be {','.join(COLUMNS)}")
    invoices: list[Invoice] = []
    seen_ids: dict[str, int] = {}
    for line, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        invoice = parse_invoice(path, line, row, rates)
        if invoice.invoice_id in seen_ids:
            raise InputError(
                f"{path}: line {line}: invoice_id {invoice.invoice_id!r} "
                f"already used on line {seen_ids[invoice.invoice_id]}"
            )
        seen_ids[invoice.invoice_id] = line
        invoices.append(invoice)
    return invoices


def parse_invoice(path: str, line: int, row: list[str], rates: dict[str, Decimal]) -> Invoice:
    where = f"{path}: line {line}"
    if len(row) != len(COLUMNS):
        raise InputError(f"{where}: expected {len(COLUMNS)} columns, found {len(row)}")
    invoice_id, customer, amount, currency, due_date, paid_date = (cell.strip() for cell in row)
    if not invoice_id:
        raise InputError(f"{where}: invoice_id is empty")
    if not customer:
        raise InputError(f"{where}: customer is empty (invoice {invoice_id})")
    currency = currency.upper()
    if currency != "EUR" and currency not in rates:
        raise InputError(f"{where}: currency {currency!r} has no rate in the rates file (invoice {invoice_id})")
    return Invoice(
        invoice_id=invoice_id,
        customer=customer,
        amount=parse_amount(where, amount),
        currency=currency,
        due_date=parse_date(where, "due_date", due_date),
        paid_date=parse_date(where, "paid_date", paid_date) if paid_date else None,
    )


def parse_amount(where: str, text: str) -> Decimal:
    if not AMOUNT_FORMAT.fullmatch(text):
        raise InputError(f"{where}: amount is {text!r}; it must look like 250.00")
    amount = Decimal(text)
    if amount <= 0:
        raise InputError(f"{where}: amount is {text!r}; it must be above 0")
    return amount


def parse_date(where: str, column: str, text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{where}: {column} is {text!r}; it must be a date like 2026-02-28") from None


if __name__ == "__main__":
    sys.exit(main())
