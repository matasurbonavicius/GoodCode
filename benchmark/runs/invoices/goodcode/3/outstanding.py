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

COLUMNS = ["invoice_id", "customer", "amount", "currency", "due_date", "paid_date"]
BASE_CURRENCY = "EUR"
CENT = Decimal("0.01")
LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7


class InputError(Exception):
    """The input files cannot be used. The message says what to fix."""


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
        invoices = read_invoices(args.invoices_path)
        rates = read_rates(args.rates_path)
        balances = outstanding_balances(invoices, rates, args.today)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps({c: str(b) for c, b in sorted(balances.items())}))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("invoices_path")
    parser.add_argument("rates_path")
    parser.add_argument("--today", type=date_argument, default=date.today())
    return parser.parse_args()


def date_argument(text: str) -> date:
    try:
        return parse_date(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error))


# ---- Decisions: plain values in, plain values out ----


def outstanding_balances(
    invoices: list[Invoice], rates: dict[str, Decimal], today: date
) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    for invoice in invoices:
        owed = Decimal("0.00")
        if invoice.paid_date is None:
            owed = owed_in_eur(invoice, rates, today)
        balances[invoice.customer] = balances.get(invoice.customer, Decimal("0.00")) + owed
    return balances


def owed_in_eur(invoice: Invoice, rates: dict[str, Decimal], today: date) -> Decimal:
    rate = Decimal(1) if invoice.currency == BASE_CURRENCY else rates.get(invoice.currency)
    if rate is None:
        raise InputError(
            f"invoice {invoice.invoice_id}: no rate for currency {invoice.currency}; "
            "add it to the rates file"
        )
    owed = invoice.amount + late_fee(invoice.amount, invoice.due_date, today)
    return (owed * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(amount: Decimal, due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal(0)
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return amount * min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# ---- Doors: parse outside data once, reject what makes no sense ----


def read_invoices(path: str) -> list[Invoice]:
    try:
        # utf-8-sig: spreadsheet exports often start with a byte-order mark.
        with open(path, newline="", encoding="utf-8-sig") as file:
            reader = csv.reader(file)
            header = next(reader, None)
            if header is None or [name.strip() for name in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}; found {header}")
            rows = [(reader.line_num, row) for row in reader if any(cell.strip() for cell in row)]
    except OSError as error:
        raise InputError(f"cannot read {path}: {error}")
    except UnicodeDecodeError as error:
        raise InputError(f"{path} is not valid UTF-8: {error}")

    invoices: list[Invoice] = []
    problems: list[str] = []
    seen_ids: dict[str, int] = {}
    for line, row in rows:
        try:
            invoice = parse_invoice(row)
            if invoice.invoice_id in seen_ids:
                raise ValueError(
                    f"invoice_id {invoice.invoice_id} already used on line {seen_ids[invoice.invoice_id]}"
                )
        except ValueError as error:
            problems.append(f"{path} line {line}: {error}")
            continue
        seen_ids[invoice.invoice_id] = line
        invoices.append(invoice)
    if problems:
        raise InputError("\n".join(problems))
    return invoices


def parse_invoice(row: list[str]) -> Invoice:
    if len(row) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} fields, found {len(row)}: {row}")
    invoice_id, customer, amount, currency, due_date, paid_date = (cell.strip() for cell in row)
    if not invoice_id:
        raise ValueError("invoice_id is empty")
    if not customer:
        raise ValueError(f"invoice {invoice_id}: customer is empty")
    try:
        return Invoice(
            invoice_id=invoice_id,
            customer=customer,
            amount=parse_decimal(amount, "amount", positive=True, places=2),
            currency=parse_currency(currency),
            due_date=parse_date(due_date),
            paid_date=parse_date(paid_date) if paid_date else None,
        )
    except ValueError as error:
        raise ValueError(f"invoice {invoice_id}: {error}")


def read_rates(path: str) -> dict[str, Decimal]:
    try:
        with open(path, encoding="utf-8-sig") as file:
            raw = json.load(file)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error}")
    except ValueError as error:
        raise InputError(f"{path} is not valid JSON: {error}")
    if not isinstance(raw, dict):
        raise InputError(f"{path} must be a JSON object mapping currency to rate")

    rates: dict[str, Decimal] = {}
    for code, text in raw.items():
        try:
            currency = parse_currency(code)
            if currency == BASE_CURRENCY:
                raise ValueError(f"{BASE_CURRENCY} is the base currency and must not be listed")
            if currency in rates:
                raise ValueError("currency listed twice")
            if not isinstance(text, str):
                raise ValueError(f"rate must be a string like \"0.92\", found {text!r}")
            rates[currency] = parse_decimal(text.strip(), "rate", positive=True)
        except ValueError as error:
            raise InputError(f"{path}, currency {code!r}: {error}")
    return rates


def parse_decimal(text: str, name: str, *, positive: bool, places: int | None = None) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{name} {text!r} is not a number")
    if not value.is_finite() or (positive and value <= 0):
        raise ValueError(f"{name} {text!r} must be a positive number")
    if places is not None and value != value.quantize(Decimal(1).scaleb(-places)):
        raise ValueError(f"{name} {text!r} must have at most {places} decimals")
    return value


def parse_currency(text: str) -> str:
    code = text.strip().upper()
    if len(code) != 3 or not code.isascii() or not code.isalpha():
        raise ValueError(f"currency {text!r} is not a 3-letter code")
    return code


def parse_date(text: str) -> date:
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"date {text!r} is not a valid YYYY-MM-DD date")
    if parsed.isoformat() != text:
        raise ValueError(f"date {text!r} is not in YYYY-MM-DD form")
    return parsed


if __name__ == "__main__":
    sys.exit(main())
