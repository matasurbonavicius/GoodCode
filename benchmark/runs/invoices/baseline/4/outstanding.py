#!/usr/bin/env python3
"""Compute outstanding EUR balance per customer, including late fees."""
import argparse
import csv
import json
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


def parse_amount(s):
    s = s.strip().replace(" ", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")          # 1,234.50
    elif "," in s:
        s = s.replace(",", ".")         # 12,50
    return Decimal(s)


def parse_date(s):
    return datetime.strptime(s.strip(), "%Y-%m-%d").date()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", type=parse_date, default=None)
    args = ap.parse_args()
    today = args.today or date.today()

    with open(args.rates, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {k.strip().upper(): Decimal(str(v).strip()) for k, v in raw.items()}
    rates["EUR"] = Decimal(1)

    totals = {}
    with open(args.invoices, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        for n, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            ident = row.get("invoice_id", "?")
            try:
                customer = row["customer"]
                paid = row["paid_date"]
                totals.setdefault(customer, Decimal(0))
                if paid:
                    continue
                amount = parse_amount(row["amount"])
                cur = row["currency"].upper()
                if cur not in rates:
                    raise KeyError("no rate for currency %r" % cur)
                days = (today - parse_date(row["due_date"])).days
                fee = Decimal(0)
                if days > 0:
                    weeks = (days + 6) // 7
                    fee = amount * min(FEE_PER_WEEK * weeks, FEE_CAP)
                eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
                totals[customer] += eur
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit("error: invoice %s (line %d): %s" % (ident, n, e))

    out = {c: "%.2f" % totals[c] for c in sorted(totals)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
