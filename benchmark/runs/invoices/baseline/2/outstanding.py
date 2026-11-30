#!/usr/bin/env python3
import csv, json, sys, argparse
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENT = Decimal("0.01")


def parse_date(s):
    return datetime.strptime(s.strip(), "%Y-%m-%d").date()


def parse_amount(s):
    s = s.strip().replace(",", "").replace(" ", "")
    return Decimal(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today")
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
                balances.setdefault(cust, Decimal(0))
                if row["paid_date"]:
                    continue
                amount = parse_amount(row["amount"])
                cur = row["currency"].upper()
                if cur not in rates:
                    raise ValueError("unknown currency %r" % cur)
                due = parse_date(row["due_date"])
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit("invoices line %d (%s): %s" % (n, row.get("invoice_id", "?"), e))
            days = (today - due).days
            fee = Decimal(0)
            if days > 0:
                weeks = (days + 6) // 7
                fee = amount * min(Decimal("0.015") * weeks, Decimal("0.20"))
            eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
            balances[cust] += eur

    out = {c: str(balances[c].quantize(CENT)) for c in sorted(balances)}
    print(json.dumps(out))


main()
