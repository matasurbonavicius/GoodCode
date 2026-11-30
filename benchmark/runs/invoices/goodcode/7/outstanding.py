"""Outstanding balance per customer, in EUR, from an invoice CSV and a rates file.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

Input files are hand-edited, so every value is checked when it is read. The
first bad value stops the run with a message naming the file, line and value:
a balance computed from a partly understood file would be wrong.
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7
CENT = Decimal("0.01")
INVOICE_COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class InputError(Exception):
    """An input file holds something that makes no sense. The message says where."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal
    currency: str
    due_date: date
    paid_date: date | None


def main() -> int:
    args = parse_arguments()
    try:
        eur_per_unit = read_rates(args.rates_path)
        invoices = read_invoices(args.invoices_path, eur_per_unit)
        balances = outstanding_balances(invoices, eur_per_unit, args.today)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps({customer: str(balance) for customer, balance in balances.items()}))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outstanding balance per customer, in EUR.")
    parser.add_argument("invoices_path", metavar="invoices.csv")
    parser.add_argument("rates_path", metavar="rates.json")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today(),
                        metavar="YYYY-MM-DD")
    return parser.parse_args()


# ---- Decisions: values in, values out ----

def outstanding_balances(
    invoices: list[Invoice], eur_per_unit: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    """Customer -> EUR balance, sorted by customer. Paid-up customers get 0.00."""
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal("0.00") if invoice.paid_date else owed_in_eur(invoice, eur_per_unit, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal("0.00")) + owed
    return dict(sorted(balances.items()))


def owed_in_eur(invoice: Invoice, eur_per_unit: dict[str, Decimal], today: date) -> Decimal:
    """Amount plus late fee, converted and rounded to cents once, half up."""
    fee = invoice.amount * late_fee_share(invoice.due_date, today)
    eur = (invoice.amount + fee) * eur_per_unit[invoice.currency]
    return eur.quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee_share(due_date: date, today: date) -> Decimal:
    """Share of the invoice amount charged as fee: 1.5% per started week late, at most 20%."""
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# ---- Doors: parse the files ----

def read_rates(path: str) -> dict[str, Decimal]:
    """Currency code -> value of one unit in EUR. EUR is not in the file; it is added here."""
    raw = read_json_object(path)
    rates = {"EUR": Decimal(1)}
    for currency, text in raw.items():
        if currency in rates:
            raise InputError(f"{path}: EUR must not be listed; it is always 1")
        rates[currency] = parse_decimal(text, f"{path}: rate for {currency}", positive=True)
    return rates


def read_json_object(path: str) -> dict:
    try:
        with open(path, encoding="utf-8-sig") as file:
            raw = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read {path}: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")
    return raw


def read_invoices(path: str, eur_per_unit: dict[str, Decimal]) -> list[Invoice]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            return parse_invoice_rows(csv.DictReader(file), path, eur_per_unit)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError(f"cannot read {path}: {error}") from error


def parse_invoice_rows(
    reader: csv.DictReader, path: str, eur_per_unit: dict[str, Decimal]
) -> list[Invoice]:
    header = [name.strip() for name in reader.fieldnames or []]
    if header != INVOICE_COLUMNS:
        raise InputError(f"{path}: columns are {header}, expected {INVOICE_COLUMNS}")
    reader.fieldnames = header

    invoices = []
    first_line_of: dict[str, int] = {}
    for row in reader:
        where = f"{path} line {reader.line_num}"
        invoice = parse_invoice(row, where, eur_per_unit)
        if invoice.invoice_id in first_line_of:
            raise InputError(f"{where}: invoice_id {invoice.invoice_id!r} already used "
                             f"on line {first_line_of[invoice.invoice_id]}")
        first_line_of[invoice.invoice_id] = reader.line_num
        invoices.append(invoice)
    return invoices


def parse_invoice(
    row: dict[str, str | None], where: str, eur_per_unit: dict[str, Decimal]
) -> Invoice:
    if None in row or None in row.values():
        raise InputError(f"{where}: expected {len(INVOICE_COLUMNS)} fields")
    field = {name: value.strip() for name, value in row.items()}
    for name in ("invoice_id", "customer", "currency"):
        if not field[name]:
            raise InputError(f"{where}: {name} is empty")
    if field["currency"] not in eur_per_unit:
        raise InputError(f"{where}: no rate for currency {field['currency']!r}; "
                         f"known: {sorted(eur_per_unit)}")
    paid_date = parse_date(field["paid_date"], f"{where}: paid_date") if field["paid_date"] else None
    return Invoice(
        invoice_id=field["invoice_id"],
        customer=field["customer"],
        amount=parse_amount(field["amount"], f"{where}: amount"),
        currency=field["currency"],
        due_date=parse_date(field["due_date"], f"{where}: due_date"),
        paid_date=paid_date,
    )


def parse_amount(text: str, where: str) -> Decimal:
    amount = parse_decimal(text, where, positive=True)
    if amount != amount.quantize(CENT):
        raise InputError(f"{where} is {text!r}; it must have at most two decimals")
    return amount


def parse_decimal(text: object, where: str, *, positive: bool) -> Decimal:
    try:
        value = Decimal(text.strip()) if isinstance(text, str) else None
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        raise InputError(f"{where} is {text!r}; it must be a number")
    if positive and value <= 0:
        raise InputError(f"{where} is {text!r}; it must be above 0")
    return value


def parse_date(text: str, where: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{where} is {text!r}; it must be a date like 2026-02-28") from None


if __name__ == "__main__":
    sys.exit(main())
