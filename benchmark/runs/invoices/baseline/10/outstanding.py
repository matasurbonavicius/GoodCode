#!/usr/bin/env python3
import csv, json, sys, argparse
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def die(msg):
    sys.stderr.write("error: %s\n" % msg)
    sys.exit(1)


def parse_amount(s, where):
    s = s.strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        die("%s: bad amount %r" % (where, s))
    if not d.is_finite():
        die("%s: bad amount %r" % (where, s))
    return d


def parse_date(s, where):
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        die("%s: bad date %r" % (where, s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("invoices")
    ap.add_argument("rates")
    ap.add_argument("--today")
    a = ap.parse_args()
    today = parse_date(a.today, "--today") if a.today else date.today()

    with open(a.rates, encoding="utf-8-sig") as f:
        raw = json.load(f)
    rates = {}
    for k, v in raw.items():
        try:
            rates[k.strip().upper()] = Decimal(str(v).strip())
        except InvalidOperation:
            die("bad rate for %s: %r" % (k, v))
    rates["EUR"] = Decimal(1)

    balances = {}
    with open(a.invoices, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames or []]
        for n, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            where = "line %d (%s)" % (n, row.get("invoice_id", ""))
            cust = row.get("customer", "")
            if not cust:
                die("%s: missing customer" % where)
            bal = balances.setdefault(cust, Decimal("0.00"))
            if row.get("paid_date"):
                continue
            amount = parse_amount(row.get("amount", ""), where)
            cur = row.get("currency", "").upper()
            if cur not in rates:
                die("%s: no rate for currency %r" % (where, cur))
            due = parse_date(row.get("due_date", ""), where)
            late = (today - due).days
            fee = Decimal(0)
            if late > 0:
                weeks = (late + 6) // 7
                pct = min(Decimal("1.5") * weeks, Decimal(20))
                fee = amount * pct / 100
            eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
            balances[cust] = bal + eur

    out = {c: "%.2f" % balances[c] for c in sorted(balances)}
    print(json.dumps(out))


main()
