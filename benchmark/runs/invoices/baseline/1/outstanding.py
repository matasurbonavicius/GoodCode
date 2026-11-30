#!/usr/bin/env python3
import argparse, csv, json, sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def die(msg):
    sys.exit("error: " + msg)


def parse_date(s, where):
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        die(f"{where}: bad date {s!r}")


def parse_dec(s, where):
    try:
        v = Decimal(s.strip().replace(",", ""))
    except InvalidOperation:
        die(f"{where}: bad number {s!r}")
    if not v.is_finite():
        die(f"{where}: bad number {s!r}")
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today")
    a = ap.parse_args()
    today = parse_date(a.today, "--today") if a.today else date.today()

    with open(a.rates, encoding="utf-8-sig") as f:
        rates = {k.strip().upper(): parse_dec(str(v), f"rate {k}")
                 for k, v in json.load(f).items()}
    rates["EUR"] = Decimal(1)

    totals = {}
    seen = set()
    with open(a.invoices, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        rd.fieldnames = [h.strip().lower() for h in rd.fieldnames or []]
        for n, row in enumerate(rd, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            where = f"row {n}"
            cust = row["customer"]
            iid = row["invoice_id"]
            if iid in seen:
                die(f"{where}: duplicate invoice_id {iid!r}")
            seen.add(iid)
            totals.setdefault(cust, Decimal(0))
            if row["paid_date"]:
                continue
            amount = parse_dec(row["amount"], where)
            cur = row["currency"].upper()
            if cur not in rates:
                die(f"{where}: no rate for currency {cur!r}")
            due = parse_date(row["due_date"], where)
            late = (today - due).days
            fee = Decimal(0)
            if late > 0:
                weeks = (late + 6) // 7
                pct = min(Decimal("1.5") * weeks, Decimal(20))
                fee = amount * pct / 100
            eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
            totals[cust] += eur

    out = {c: str(totals[c].quantize(CENT)) for c in sorted(totals)}
    print(json.dumps(out))


main()
