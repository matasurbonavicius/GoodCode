"""Outstanding balance in EUR per customer, from an invoices CSV and a rates JSON.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal("0.01")
LATE_FEE_PERCENT_PER_WEEK = Decimal("1.5")
LATE_FEE_PERCENT_CAP = Decimal("20")
BASE_CURRENCY = "EUR"
INVOICE_COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class InputError(Exception):
    """The input files are not usable; the message lists every problem found."""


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
        rates = read_rates(args.rates_file)
        invoices = read_invoices(args.invoices_file, rates)
    except InputError as error:
        print(error, file=sys.stderr)
        return 1
    balances = outstanding_balances(invoices, rates, args.today)
    print(json.dumps({customer: str(balances[customer]) for customer in sorted(balances)}))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices_file", type=Path)
    parser.add_argument("rates_file", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    return parser.parse_args()


# --- Decide: pure functions over parsed values -------------------------------


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances = {invoice.customer: Decimal("0.00") for invoice in invoices}
    for invoice in invoices:
        if invoice.paid_date is None:
            balances[invoice.customer] += owed_in_eur(invoice, rates, today)
    return balances


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    owed = invoice.amount + late_fee(invoice, today)
    rate = Decimal(1) if invoice.currency == BASE_CURRENCY else rates[invoice.currency]
    return (owed * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(invoice: Invoice, today: date) -> Decimal:
    days_late = (today - invoice.due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = (days_late + 6) // 7
    percent = min(LATE_FEE_PERCENT_PER_WEEK * started_weeks, LATE_FEE_PERCENT_CAP)
    return invoice.amount * percent / 100


# --- Doors: parse the files once, reject what makes no sense -----------------


def read_rates(path: Path) -> dict[str, Decimal]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise InputError(f"{path}: cannot read rates: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")

    problems: list[str] = []
    rates: dict[str, Decimal] = {}
    for currency, text in raw.items():
        try:
            if currency != currency.strip().upper() or currency == BASE_CURRENCY:
                raise ValueError(f"currency code must be upper case and not {BASE_CURRENCY}")
            rates[currency] = parse_positive_decimal(text)
        except ValueError as error:
            problems.append(f"{path}: rate for {currency!r}: {error}")
    raise_if_any(problems)
    return rates


def read_invoices(path: Path, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, restkey="<extra>")
            if reader.fieldnames != INVOICE_COLUMNS:
                raise InputError(
                    f"{path}: columns are {reader.fieldnames}, expected {INVOICE_COLUMNS}"
                )
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError(f"{path}: cannot read invoices: {error}") from error

    problems: list[str] = []
    invoices: list[Invoice] = []
    row_of_id: dict[str, int] = {}
    for index, row in enumerate(rows):
        number = index + 1
        try:
            invoice = parse_invoice(row, rates)
        except ValueError as error:
            problems.append(f"{path} row {number}: {error}")
            continue
        if invoice.invoice_id in row_of_id:
            problems.append(
                f"{path} row {number}: duplicate invoice_id {invoice.invoice_id!r}"
                f" (first on row {row_of_id[invoice.invoice_id]})"
            )
            continue
        row_of_id[invoice.invoice_id] = number
        invoices.append(invoice)
    raise_if_any(problems)
    return invoices


def parse_invoice(row: dict[str, str | list[str] | None], rates: dict[str, Decimal]) -> Invoice:
    if "<extra>" in row:
        raise ValueError(f"{len(row['<extra>'])} more fields than the {len(INVOICE_COLUMNS)} columns")
    if None in row.values():
        raise ValueError(f"fewer fields than the {len(INVOICE_COLUMNS)} columns")
    fields = {name: value.strip() for name, value in row.items()}

    invoice_id = require_text(fields, "invoice_id")
    customer = require_text(fields, "customer")
    currency = require_text(fields, "currency").upper()
    if currency != BASE_CURRENCY and currency not in rates:
        raise ValueError(f"currency {currency!r} has no rate in the rates file")
    due_date = parse_date(fields["due_date"], "due_date")
    paid_date = parse_date(fields["paid_date"], "paid_date") if fields["paid_date"] else None
    return Invoice(
        invoice_id=invoice_id,
        customer=customer,
        amount=parse_amount(fields["amount"]),
        currency=currency,
        due_date=due_date,
        paid_date=paid_date,
    )


def require_text(fields: dict[str, str], name: str) -> str:
    if not fields[name]:
        raise ValueError(f"{name} is empty")
    return fields[name]


def parse_amount(text: str) -> Decimal:
    amount = parse_positive_decimal(text)
    if amount != amount.quantize(CENT):
        raise ValueError(f"amount {text!r} has more than two decimals")
    return amount


def parse_positive_decimal(text: object) -> Decimal:
    if not isinstance(text, str):
        raise ValueError(f"{text!r} must be a string such as \"0.92\"")
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"{text!r} is not a number") from None
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{text!r} must be a finite number above 0")
    return value


def parse_date(text: str, name: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} {text!r} is not a YYYY-MM-DD date") from None


def raise_if_any(problems: list[str]) -> None:
    if problems:
        raise InputError("\n".join(problems))


if __name__ == "__main__":
    sys.exit(main())
