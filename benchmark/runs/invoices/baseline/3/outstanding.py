#!/usr/bin/env python3
import csv, json, sys, argparse
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def die(msg):
    print("error: " + msg, file=sys.stderr)
    sys.exit(1)


def parse_date(s, where):
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        die("bad date %r (%s)" % (s, where))


def parse_amount(s, where):
    t = s.strip().replace(" ", "")
    try:
        v = Decimal(t)
    except InvalidOperation:
        die("bad amount %r (%s)" % (s, where))
    if not v.is_finite():
        die("bad amount %r (%s)" % (s, where))
    return v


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

    totals = {}
    seen = set()
    with open(a.invoices, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        rd.fieldnames = [h.strip().lower() for h in rd.fieldnames or []]
        for n, row in enumerate(rd, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            where = "line %d" % n
            iid = row.get("invoice_id", "")
            if iid in seen:
                die("duplicate invoice_id %r (%s)" % (iid, where))
            seen.add(iid)
            cust = row.get("customer", "")
            if not cust:
                die("missing customer (%s)" % where)
            totals.setdefault(cust, Decimal("0.00"))
            if row.get("paid_date"):
                continue
            amount = parse_amount(row.get("amount", ""), where)
            cur = row.get("currency", "").upper()
            if cur not in rates:
                die("no rate for currency %r (%s)" % (cur, where))
            due = parse_date(row.get("due_date", ""), where)
            days = (today - due).days
            fee = Decimal(0)
            if days > 0:
                weeks = (days + 6) // 7
                pct = min(Decimal("0.015") * weeks, Decimal("0.20"))
                fee = amount * pct
            eur = ((amount + fee) * rates[cur]).quantize(CENT, ROUND_HALF_UP)
            totals[cust] += eur

    out = {c: "%.2f" % totals[c] for c in sorted(totals)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
