"""Print each customer's outstanding balance in EUR as JSON.

Usage: python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]

The input files are edited by hand, so every row is checked when it is read.
Any problem is reported with its line, and nothing is printed until the files
are clean: a balance computed from a partial reading would be silently wrong.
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
LATE_FEE_PER_WEEK = Decimal("0.015")
LATE_FEE_CAP = Decimal("0.20")
DAYS_PER_WEEK = 7
CENT = Decimal("0.01")


class InputError(Exception):
    """The input files contain problems; the message lists all of them."""


@dataclass(frozen=True)
class UnpaidInvoice:
    customer: str
    amount: Decimal
    currency: str
    due_date: date


def main() -> int:
    args = parse_arguments()
    try:
        rates = read_rates(args.rates_path)
        customers, unpaid_invoices = read_invoices(args.invoices_path, rates)
    except InputError as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Cannot read input: {error}", file=sys.stderr)
        return 1

    balances = outstanding_balances(customers, unpaid_invoices, rates, args.today)
    print(json.dumps(balances))
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("invoices_path")
    parser.add_argument("rates_path")
    parser.add_argument("--today", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    if args.today is None:
        args.today = date.today()
    return args


# --- Calculation: values in, values out ---------------------------------


def outstanding_balances(
    customers: set[str],
    unpaid_invoices: list[UnpaidInvoice],
    rates: dict[str, Decimal],
    today: date,
) -> dict[str, str]:
    balances = {customer: Decimal("0") for customer in customers}
    for invoice in unpaid_invoices:
        balances[invoice.customer] += invoice_value_in_eur(invoice, rates, today)
    return {customer: f"{balances[customer]:.2f}" for customer in sorted(balances)}


def invoice_value_in_eur(
    invoice: UnpaidInvoice, rates: dict[str, Decimal], today: date
) -> Decimal:
    total = invoice.amount + late_fee(invoice.amount, invoice.due_date, today)
    return (total * rates[invoice.currency]).quantize(CENT, rounding=ROUND_HALF_UP)


def late_fee(amount: Decimal, due_date: date, today: date) -> Decimal:
    days_late = (today - due_date).days
    if days_late <= 0:
        return Decimal("0")
    started_weeks = -(-days_late // DAYS_PER_WEEK)
    return amount * min(LATE_FEE_PER_WEEK * started_weeks, LATE_FEE_CAP)


# --- Doors: parse the files, reject what makes no sense -----------------


def read_rates(path: str) -> dict[str, Decimal]:
    with open(path, encoding="utf-8-sig") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error
    if not isinstance(raw, dict):
        raise InputError(f"{path}: expected an object mapping currency to rate")

    problems = []
    rates = {BASE_CURRENCY: Decimal("1")}
    for currency, text in raw.items():
        if currency == BASE_CURRENCY:
            problems.append(f"{path}: {BASE_CURRENCY} must not be listed")
            continue
        rate = parse_decimal(text)
        if rate is None or rate <= 0:
            problems.append(
                f"{path}: rate for {currency!r} is {text!r}; "
                "it must be a string holding a number above 0"
            )
            continue
        rates[currency] = rate
    raise_if_any(problems)
    return rates


def read_invoices(
    path: str, rates: dict[str, Decimal]
) -> tuple[set[str], list[UnpaidInvoice]]:
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        if header is None or [name.strip() for name in header] != COLUMNS:
            raise InputError(f"{path}: header must be {','.join(COLUMNS)}; found {header}")

        problems = []
        first_line_of_id: dict[str, int] = {}
        customers: set[str] = set()
        unpaid_invoices = []
        for row in reader:
            line = reader.line_num
            if len(row) != len(COLUMNS):
                problems.append(
                    f"{path} line {line}: expected {len(COLUMNS)} fields, found {len(row)}"
                )
                continue
            fields = dict(zip(COLUMNS, (value.strip() for value in row)))
            row_problems = check_invoice_fields(fields, rates)
            invoice_id = fields["invoice_id"]
            if invoice_id in first_line_of_id:
                row_problems.append(
                    f"invoice_id {invoice_id!r} already used on line {first_line_of_id[invoice_id]}"
                )
            first_line_of_id.setdefault(invoice_id, line)
            if row_problems:
                problems.extend(f"{path} line {line}: {problem}" for problem in row_problems)
                continue

            customers.add(fields["customer"])
            if not fields["paid_date"]:
                unpaid_invoices.append(
                    UnpaidInvoice(
                        customer=fields["customer"],
                        amount=Decimal(fields["amount"]),
                        currency=fields["currency"],
                        due_date=date.fromisoformat(fields["due_date"]),
                    )
                )
    raise_if_any(problems)
    return customers, unpaid_invoices


def check_invoice_fields(fields: dict[str, str], rates: dict[str, Decimal]) -> list[str]:
    """Return what is wrong with one row; an empty list means it is clean."""
    problems = []
    if not fields["invoice_id"]:
        problems.append("invoice_id is empty")
    if not fields["customer"]:
        problems.append("customer is empty")
    amount = parse_decimal(fields["amount"])
    if amount is None or amount <= 0:
        problems.append(f"amount is {fields['amount']!r}; it must be a number above 0")
    if fields["currency"] not in rates:
        problems.append(
            f"currency is {fields['currency']!r}; it must be {BASE_CURRENCY} or have a rate"
        )
    if not is_iso_date(fields["due_date"]):
        problems.append(f"due_date is {fields['due_date']!r}; it must be YYYY-MM-DD")
    if fields["paid_date"] and not is_iso_date(fields["paid_date"]):
        problems.append(
            f"paid_date is {fields['paid_date']!r}; it must be YYYY-MM-DD or empty"
        )
    return problems


def parse_decimal(text: object) -> Decimal | None:
    if not isinstance(text, str):
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def is_iso_date(text: str) -> bool:
    try:
        return len(text) == 10 and date.fromisoformat(text) is not None
    except ValueError:
        return False


def raise_if_any(problems: list[str]) -> None:
    if problems:
        raise InputError("\n".join(problems))


if __name__ == "__main__":
    sys.exit(main())
