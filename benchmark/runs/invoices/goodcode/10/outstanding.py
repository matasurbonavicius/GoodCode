"""Outstanding balance per customer, in EUR, from an invoice CSV and a rates file.

    python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

Any problem in the input files stops the run with every problem listed:
a balance computed from a partly understood file would be wrong without anyone knowing.
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

LATE_FEE_RATE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7
CENT = Decimal("0.01")

BASE_CURRENCY = "EUR"
COLUMNS = ("invoice_id", "customer", "amount", "currency", "due_date", "paid_date")


class InputError(Exception):
    """The input files are not usable. Carries one message per problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal  # in `currency`
    currency: str
    due_date: date
    paid_date: date | None  # None: unpaid


def main() -> int:
    args = parse_arguments()
    today = args.today or date.today()
    try:
        rates = read_rates(args.rates_file)
        invoices = read_invoices(args.invoices_file, rates)
    except InputError as error:
        for problem in error.problems:
            print(problem, file=sys.stderr)
        return 1

    balances = outstanding_balances(invoices, rates, today)
    print(json.dumps(format_balances(balances)))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outstanding balance per customer, in EUR.")
    parser.add_argument("invoices_file", type=Path)
    parser.add_argument("rates_file", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, help="YYYY-MM-DD, default: current date")
    return parser.parse_args()


# --- Calculation: values in, values out ---------------------------------------


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal(0) if invoice.paid_date else amount_owed_in_eur(invoice, rates, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal(0)) + owed
    return balances


def amount_owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    fee = late_fee(invoice.amount, invoice.due_date, today)
    rate = Decimal(1) if invoice.currency == BASE_CURRENCY else rates[invoice.currency]
    return ((invoice.amount + fee) * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(amount: Decimal, due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return amount * min(started_weeks * LATE_FEE_RATE_PER_WEEK, LATE_FEE_CAP)


def format_balances(balances: dict[str, Decimal]) -> dict[str, str]:
    return {customer: f"{balances[customer]:.2f}" for customer in sorted(balances)}


# --- Doors: raw files in, typed values or InputError out ------------------------


def read_rates(path: Path) -> dict[str, Decimal]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise InputError([f"{path}: cannot read rates: {error}"]) from error
    if not isinstance(raw, dict):
        raise InputError([f"{path}: expected a JSON object mapping currency to rate"])

    rates: dict[str, Decimal] = {}
    problems: list[str] = []
    for key, value in raw.items():
        currency = key.strip().upper()
        try:
            if currency in rates:
                raise ValueError("listed twice")
            if currency == BASE_CURRENCY:
                raise ValueError(f"{BASE_CURRENCY} is the base currency and must not be listed")
            if not isinstance(value, str):
                raise ValueError(f"rate must be a string, got {value!r}")
            rates[currency] = parse_decimal(value, "rate")
            if rates[currency] <= 0:
                raise ValueError(f"rate must be above 0, got {value!r}")
        except ValueError as error:
            problems.append(f"{path}: currency {key!r}: {error}")
    if problems:
        raise InputError(problems)
    return rates


def read_invoices(path: Path, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.reader(file)
            rows = list(enumerate(reader, start=1))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError([f"{path}: cannot read invoices: {error}"]) from error

    if not rows:
        raise InputError([f"{path}: file is empty, expected a header line with {', '.join(COLUMNS)}"])
    header = tuple(name.strip() for name in rows[0][1])
    if header != COLUMNS:
        raise InputError([f"{path}: header is {', '.join(header)}; expected {', '.join(COLUMNS)}"])

    invoices: list[Invoice] = []
    problems: list[str] = []
    line_of_invoice_id: dict[str, int] = {}
    for line, cells in rows[1:]:
        if not any(cell.strip() for cell in cells):
            continue
        try:
            invoice = parse_invoice(cells, rates)
            if invoice.invoice_id in line_of_invoice_id:
                raise ValueError(
                    f"invoice_id {invoice.invoice_id!r} already used on line "
                    f"{line_of_invoice_id[invoice.invoice_id]}"
                )
        except ValueError as error:
            problems.append(f"{path} line {line}: {error}")
            continue
        line_of_invoice_id[invoice.invoice_id] = line
        invoices.append(invoice)
    if problems:
        raise InputError(problems)
    return invoices


def parse_invoice(cells: list[str], rates: dict[str, Decimal]) -> Invoice:
    if len(cells) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} columns, found {len(cells)}")
    invoice_id, customer, amount, currency, due_date, paid_date = (cell.strip() for cell in cells)

    if not invoice_id:
        raise ValueError("invoice_id is empty")
    if not customer:
        raise ValueError(f"invoice {invoice_id}: customer is empty")
    try:
        parsed_amount = parse_amount(amount)
        parsed_currency = parse_currency(currency, rates)
        parsed_due_date = parse_date(due_date, "due_date")
        parsed_paid_date = parse_date(paid_date, "paid_date") if paid_date else None
    except ValueError as error:
        raise ValueError(f"invoice {invoice_id}: {error}") from error
    return Invoice(invoice_id, customer, parsed_amount, parsed_currency, parsed_due_date, parsed_paid_date)


def parse_amount(text: str) -> Decimal:
    amount = parse_decimal(text, "amount")
    if amount <= 0:
        raise ValueError(f"amount must be above 0, got {text!r}")
    if amount != amount.quantize(CENT):
        raise ValueError(f"amount must have at most two decimals, got {text!r}")
    return amount


def parse_currency(text: str, rates: dict[str, Decimal]) -> str:
    currency = text.upper()
    if currency != BASE_CURRENCY and currency not in rates:
        raise ValueError(f"currency {text!r} has no rate in the rates file")
    return currency


def parse_date(text: str, column: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{column} must be a date like 2026-02-28, got {text!r}") from None


def parse_decimal(text: str, what: str) -> Decimal:
    try:
        number = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"{what} must be a number, got {text!r}") from None
    if not number.is_finite():
        raise ValueError(f"{what} must be a finite number, got {text!r}")
    return number


if __name__ == "__main__":
    sys.exit(main())
