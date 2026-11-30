#!/usr/bin/env python3
"""Compute outstanding EUR balance per customer."""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

FEE_PER_WEEK = Decimal("0.015")
FEE_CAP = Decimal("0.20")
CENT = Decimal("0.01")


def parse_date(s, what):
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        raise ValueError(f"bad {what} {s!r}")


def parse_amount(s):
    s = s.strip().replace(",", "").replace(" ", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"bad amount {s!r}")
    if not d.is_finite():
        raise ValueError(f"bad amount {s!r}")
    return d


def load_rates(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {"EUR": Decimal(1)}
    for k, v in raw.items():
        try:
            rates[k.strip().upper()] = Decimal(str(v).strip())
        except InvalidOperation:
            raise ValueError(f"bad rate for {k}: {v!r}")
    return rates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    today = parse_date(a.today, "--today") if a.today else date.today()
    rates = load_rates(a.rates)

    totals = {}
    seen = set()
    with open(a.invoices, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames or []]
        for n, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            try:
                inv = row["invoice_id"]
                if inv in seen:
                    raise ValueError(f"duplicate invoice_id {inv!r}")
                seen.add(inv)
                cust = row["customer"]
                if not cust:
                    raise ValueError("missing customer")
                totals.setdefault(cust, Decimal(0))
                if row["paid_date"]:
                    parse_date(row["paid_date"], "paid_date")
                    continue
                amount = parse_amount(row["amount"])
                cur = row["currency"].upper()
                if cur not in rates:
                    raise ValueError(f"no rate for currency {cur!r}")
                due = parse_date(row["due_date"], "due_date")
                late = (today - due).days
                fee = Decimal(0)
                if late > 0:
                    weeks = (late + 6) // 7
                    fee = amount * min(FEE_PER_WEEK * weeks, FEE_CAP)
                eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
                totals[cust] += eur
            except (ValueError, KeyError) as e:
                sys.exit(f"{a.invoices} line {n}: {e}")

    out = {c: f"{totals[c].quantize(CENT):.2f}" for c in sorted(totals)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
