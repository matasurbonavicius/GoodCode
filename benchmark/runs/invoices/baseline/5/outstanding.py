#!/usr/bin/env python3
import csv, json, sys, argparse
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENT = Decimal("0.01")


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%d").date()


def parse_amount(s):
    s = (s or "").strip().replace(",", "").replace(" ", "")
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

    totals = {}
    with open(a.invoices, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        for n, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            cust = row["customer"]
            totals.setdefault(cust, Decimal(0))
            try:
                if row.get("paid_date"):
                    parse_date(row["paid_date"])
                    continue
                amount = parse_amount(row["amount"])
                due = parse_date(row["due_date"])
                cur = row["currency"].upper()
                rate = rates[cur]
            except (ValueError, InvalidOperation, KeyError) as e:
                print(f"line {n} ({row.get('invoice_id')}): bad data: {e!r}", file=sys.stderr)
                sys.exit(1)
            late = (today - due).days
            fee = Decimal(0)
            if late > 0:
                weeks = (late + 6) // 7
                pct = min(Decimal("0.015") * weeks, Decimal("0.20"))
                fee = amount * pct
            eur = ((amount + fee) * rate).quantize(CENT, rounding=ROUND_HALF_UP)
            totals[cust] += eur

    out = {c: str(totals[c].quantize(CENT, rounding=ROUND_HALF_UP)) for c in sorted(totals)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
