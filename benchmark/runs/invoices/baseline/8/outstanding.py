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

    totals = {}
    with open(a.invoices, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        for n, row in enumerate(reader, 2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            cust = row["customer"]
            totals.setdefault(cust, Decimal(0))
            if row["paid_date"]:
                continue
            try:
                amount = parse_amount(row["amount"])
                cur = row["currency"].upper()
                rate = rates[cur]
                due = parse_date(row["due_date"])
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit(f"row {n} ({row.get('invoice_id')}): bad data: {e!r}")
            days = (today - due).days
            fee_pct = Decimal(0)
            if days > 0:
                weeks = (days + 6) // 7
                fee_pct = min(Decimal("0.015") * weeks, Decimal("0.20"))
            total = amount + amount * fee_pct
            totals[cust] += (total * rate).quantize(CENT, rounding=ROUND_HALF_UP)

    out = {c: str(totals[c].quantize(CENT)) for c in sorted(totals)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
