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

FEE_PERCENT_PER_WEEK = Decimal("1.5")
FEE_PERCENT_CAP = Decimal("20")
CENT = Decimal("0.01")
INVOICE_COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]


class InputError(Exception):
    """An input file holds something that makes no sense. The message says where."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer: str
    amount: Decimal  # in `currency`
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
    print(json.dumps({customer: str(balance) for customer, balance in balances.items()}))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outstanding balance in EUR per customer.")
    parser.add_argument("invoices_path")
    parser.add_argument("rates_path")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    return parser.parse_args()


# --- Logic: values in, values out ---


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    """Customer -> EUR balance, sorted by customer. Paid-up customers get 0.00."""
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal("0.00") if invoice.paid_date else owed_in_eur(invoice, rates, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal("0.00")) + owed
    return dict(sorted(balances.items()))


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    """Amount plus late fee, converted, rounded half up to cents."""
    total = invoice.amount + late_fee(invoice.amount, invoice.due_date, today)
    rate = Decimal(1) if invoice.currency == "EUR" else rates[invoice.currency]
    return (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(amount: Decimal, due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = (days_late + 6) // 7
    percent = min(FEE_PERCENT_PER_WEEK * started_weeks, FEE_PERCENT_CAP)
    return amount * percent / 100


# --- Doors: files are parsed here, once ---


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
    rate = parse_decimal(value)
    if rate is None or rate <= 0:
        raise InputError(f"{path}: rate for {code} is {value!r}; it must be a number above 0")
    return rate


def read_invoices(path: str, rates: dict[str, Decimal]) -> list[Invoice]:
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or [name.strip() for name in reader.fieldnames] != INVOICE_COLUMNS:
            raise InputError(f"{path}: header must be {','.join(INVOICE_COLUMNS)}; found {reader.fieldnames}")
        reader.fieldnames = INVOICE_COLUMNS
        invoices: list[Invoice] = []
        seen_ids: dict[str, int] = {}
        for row in reader:
            where = f"{path} line {reader.line_num}"
            invoice = parse_invoice(row, where, rates)
            if invoice.invoice_id in seen_ids:
                raise InputError(
                    f"{where}: invoice_id {invoice.invoice_id!r} already used on line {seen_ids[invoice.invoice_id]}"
                )
            seen_ids[invoice.invoice_id] = reader.line_num
            invoices.append(invoice)
    return invoices


def parse_invoice(row: dict[str, str | None], where: str, rates: dict[str, Decimal]) -> Invoice:
    if None in row or None in row.values():
        raise InputError(f"{where}: expected {len(INVOICE_COLUMNS)} columns")
    fields = {name: value.strip() for name, value in row.items()}

    for name in ("invoice_id", "customer"):
        if not fields[name]:
            raise InputError(f"{where}: {name} is empty")

    amount = parse_decimal(fields["amount"])
    if amount is None or amount <= 0 or amount != amount.quantize(CENT):
        raise InputError(f"{where}: amount is {fields['amount']!r}; it must be a number above 0 with at most two decimals")

    currency = fields["currency"]
    if currency != "EUR" and currency not in rates:
        raise InputError(f"{where}: currency is {currency!r}; it is not EUR and has no rate in the rates file")

    return Invoice(
        invoice_id=fields["invoice_id"],
        customer=fields["customer"],
        amount=amount,
        currency=currency,
        due_date=parse_date(fields["due_date"], "due_date", where),
        paid_date=parse_date(fields["paid_date"], "paid_date", where) if fields["paid_date"] else None,
    )


def parse_decimal(text: str) -> Decimal | None:
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def parse_date(text: str, column: str, where: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise InputError(f"{where}: {column} is {text!r}; it must be a date like 2026-02-28") from error


if __name__ == "__main__":
    sys.exit(main())
