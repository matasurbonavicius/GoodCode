"""Outstanding balance in EUR per customer, from an invoice CSV and a rates file."""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7
CENT = Decimal("0.01")
NO_MONEY = Decimal("0.00")

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class InputError(Exception):
    """A file holds data that cannot be used. The message says where and why."""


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
        rates = read_rates(args.rates)
        invoices = read_invoices(args.invoices, rates)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    balances = outstanding_balances(invoices, rates, args.today)
    print(json.dumps({customer: str(balance) for customer, balance in sorted(balances.items())}))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoices", type=Path)
    parser.add_argument("rates", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    return parser.parse_args()


# --- Logic: values in, values out ---


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = NO_MONEY
        if invoice.paid_date is None:
            owed = owed_in_eur(invoice, rates[invoice.currency], today)
        balances[invoice.customer] = balances.get(invoice.customer, NO_MONEY) + owed
    return balances


def owed_in_eur(invoice: Invoice, eur_per_unit: Decimal, today: date) -> Decimal:
    fee = invoice.amount * late_fee_fraction(invoice.due_date, today)
    return ((invoice.amount + fee) * eur_per_unit).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee_fraction(due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# --- Doors: files are parsed here, once ---


def read_rates(path: Path) -> dict[str, Decimal]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read rates file {path}: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")

    rates: dict[str, Decimal] = {"EUR": Decimal(1)}
    for currency, text in raw.items():
        code = currency.strip().upper()
        if code in rates:
            raise InputError(f"{path}: currency {code} is listed twice or is EUR, which is implied")
        rates[code] = parse_decimal(text, f"{path}: rate for {currency}", positive=True)
    return rates


def read_invoices(path: Path, rates: dict[str, Decimal]) -> list[Invoice]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, skipinitialspace=True)
            if reader.fieldnames is None or [n.strip() for n in reader.fieldnames] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}")
            reader.fieldnames = COLUMNS
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError(f"cannot read invoices file {path}: {error}") from error

    invoices: list[Invoice] = []
    seen_ids: set[str] = set()
    for line_number, row in enumerate(rows, start=2):
        where = f"{path} line {line_number}"
        invoice = parse_invoice(row, where, rates)
        if invoice.invoice_id in seen_ids:
            raise InputError(f"{where}: invoice_id {invoice.invoice_id} appears twice")
        seen_ids.add(invoice.invoice_id)
        invoices.append(invoice)
    return invoices


def parse_invoice(row: dict[str, str | None], where: str, rates: dict[str, Decimal]) -> Invoice:
    if None in row.values():
        raise InputError(f"{where}: row has fewer than {len(COLUMNS)} columns")
    if None in row:
        raise InputError(f"{where}: row has more than {len(COLUMNS)} columns")
    fields = {name: value.strip() for name, value in row.items()}

    for name in ("invoice_id", "customer"):
        if not fields[name]:
            raise InputError(f"{where}: {name} is empty")

    currency = fields["currency"].upper()
    if currency not in rates:
        raise InputError(f"{where}: no rate for currency '{fields['currency']}'")

    amount = parse_decimal(fields["amount"], f"{where}: amount", positive=True)
    if amount != amount.quantize(CENT):
        raise InputError(f"{where}: amount {fields['amount']} has more than two decimals")

    paid_text = fields["paid_date"]
    return Invoice(
        invoice_id=fields["invoice_id"],
        customer=fields["customer"],
        amount=amount,
        currency=currency,
        due_date=parse_date(fields["due_date"], f"{where}: due_date"),
        paid_date=parse_date(paid_text, f"{where}: paid_date") if paid_text else None,
    )


def parse_decimal(text: object, what: str, positive: bool) -> Decimal:
    if not isinstance(text, str):
        raise InputError(f"{what} must be a string, got {text!r}")
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise InputError(f"{what} is not a number: '{text}'") from None
    if not value.is_finite() or (positive and value <= 0):
        raise InputError(f"{what} must be a finite number above 0, got '{text}'")
    return value


def parse_date(text: str, what: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{what} is not an ISO date (YYYY-MM-DD): '{text}'") from None


if __name__ == "__main__":
    sys.exit(main())
