"""Outstanding balance in EUR per customer, from an invoice CSV and a rates file.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

Any bad input stops the run with a message naming the file, line and value.
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

EXPECTED_COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
BASE_CURRENCY = "EUR"
LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7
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
    paid_date: date | None


def main() -> int:
    args = parse_arguments()
    try:
        rates = read_rates(args.rates_file)
        invoices = read_invoices(args.invoices_file, rates)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    balances = outstanding_balances(invoices, rates, args.today)
    print(json.dumps({customer: str(balance) for customer, balance in sorted(balances.items())}))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outstanding balance in EUR per customer.")
    parser.add_argument("invoices_file")
    parser.add_argument("rates_file")
    parser.add_argument("--today", type=parse_iso_date_argument, default=date.today())
    return parser.parse_args()


def parse_iso_date_argument(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date in the form YYYY-MM-DD")


# ---- Decide: no files, no clock ------------------------------------------------------------


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances = {invoice.customer: Decimal("0.00") for invoice in invoices}
    for invoice in invoices:
        if invoice.paid_date is None:
            balances[invoice.customer] += owed_in_eur(invoice, rates, today)
    return balances


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    owed = invoice.amount * (1 + late_fee_fraction(invoice.due_date, today))
    rate = Decimal(1) if invoice.currency == BASE_CURRENCY else rates[invoice.currency]
    # Rounded per invoice, before summing: the balance is the sum of whole cents.
    return (owed * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee_fraction(due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# ---- Doors: parse and check everything from the files --------------------------------------


def read_rates(path: str) -> dict[str, Decimal]:
    try:
        with open(path, encoding="utf-8-sig") as file:
            raw = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"{path}: cannot read rates: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")

    rates = {}
    for code, text in raw.items():
        if not isinstance(text, str):
            raise InputError(f'{path}: rate for {code!r} must be a string like "0.92", got {text!r}')
        currency = code.strip().upper()
        if currency == BASE_CURRENCY:
            raise InputError(f"{path}: {BASE_CURRENCY} must not be listed")
        if currency in rates:
            raise InputError(f"{path}: currency {currency} is listed more than once")
        rates[currency] = parse_positive_decimal(text, f"{path}: rate for {code!r}")
    return rates


def read_invoices(path: str, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, skipinitialspace=True)
            reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
            if reader.fieldnames != EXPECTED_COLUMNS:
                raise InputError(
                    f"{path}: columns must be {', '.join(EXPECTED_COLUMNS)}; "
                    f"found {', '.join(reader.fieldnames)}"
                )
            rows = list(reader)
    except (OSError, csv.Error, UnicodeDecodeError) as error:
        raise InputError(f"{path}: cannot read invoices: {error}") from error

    invoices = []
    seen_ids = set()
    for line_number, row in enumerate(rows, start=2):
        where = f"{path} line {line_number}"
        if None in row or None in row.values():
            raise InputError(f"{where}: expected {len(EXPECTED_COLUMNS)} fields per row")
        invoice = parse_invoice({key: value.strip() for key, value in row.items()}, where, rates)
        if invoice.invoice_id in seen_ids:
            raise InputError(f"{where}: invoice_id {invoice.invoice_id!r} appears more than once")
        seen_ids.add(invoice.invoice_id)
        invoices.append(invoice)
    return invoices


def parse_invoice(row: dict[str, str], where: str, rates: dict[str, Decimal]) -> Invoice:
    for name in ("invoice_id", "customer"):
        if not row[name]:
            raise InputError(f"{where}: {name} is empty")

    currency = row["currency"].upper()
    if currency != BASE_CURRENCY and currency not in rates:
        raise InputError(f"{where}: currency {row['currency']!r} has no rate in the rates file")

    paid_text = row["paid_date"]
    return Invoice(
        invoice_id=row["invoice_id"],
        customer=row["customer"],
        amount=parse_positive_decimal(row["amount"], f"{where}: amount"),
        currency=currency,
        due_date=parse_iso_date(row["due_date"], f"{where}: due_date"),
        paid_date=parse_iso_date(paid_text, f"{where}: paid_date") if paid_text else None,
    )


def parse_positive_decimal(text: str, what: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise InputError(f"{what} is {text!r}, not a number") from None
    if not value.is_finite() or value <= 0:
        raise InputError(f"{what} is {text!r}, it must be a number above 0")
    return value


def parse_iso_date(text: str, what: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise InputError(f"{what} is {text!r}, it must be a date like 2026-02-28") from None


if __name__ == "__main__":
    sys.exit(main())
