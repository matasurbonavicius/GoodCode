#!/usr/bin/env python3
"""Compute outstanding balance per customer in EUR."""
import argparse
import csv
import json
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def parse_date(s):
    return datetime.strptime(s.strip(), "%Y-%m-%d").date()


def parse_amount(s):
    s = s.strip()
    if "," in s and "." not in s:
        s = s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    else:
        s = s.replace(",", "")
    return Decimal(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    today = parse_date(a.today) if a.today else date.today()

    with open(a.rates, encoding="utf-8-sig") as f:
        rates = {k.strip().upper(): Decimal(str(v).strip()) for k, v in json.load(f).items()}
    rates["EUR"] = Decimal(1)

    balances = {}
    with open(a.invoices, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        for n, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            try:
                cust = row["customer"]
                bal = balances.setdefault(cust, Decimal("0.00"))
                if row["paid_date"]:
                    continue
                amount = parse_amount(row["amount"])
                cur = row["currency"].upper()
                if cur not in rates:
                    raise ValueError("unknown currency %r" % row["currency"])
                days = (today - parse_date(row["due_date"])).days
                fee = Decimal(0)
                if days > 0:
                    weeks = (days + 6) // 7
                    pct = min(Decimal("1.5") * weeks, Decimal(20))
                    fee = amount * pct / 100
                eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
                balances[cust] = bal + eur
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit("invoices row %d (%s): %s" % (n, row.get("invoice_id", "?"), e))

    out = {c: "%.2f" % balances[c] for c in sorted(balances)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
