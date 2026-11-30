# Task: outstanding balances

Write a Python 3 command-line program in this directory. Standard library only.

```
python3 outstanding.py invoices.csv rates.json [--today YYYY-MM-DD]
```

**Input**

- `invoices.csv` has the columns `invoice_id, customer, amount, currency, due_date, paid_date`.
  `invoice_id` is unique. `amount` is a positive number with two decimals.
  Dates are ISO (`2026-02-28`). An empty `paid_date` means the invoice is unpaid.
- `rates.json` maps a currency code to the value of one unit in EUR, as a string:
  `{"USD": "0.92"}`. EUR is not listed.

**What to compute**

For every customer, the outstanding balance in EUR: the sum, over that customer's
unpaid invoices, of the invoice amount plus its late fee.

- Late fee: 1.5% of the invoice amount for every started week after the due date,
  as of today (`--today`, default: the current date): 1 to 7 days late is one week,
  8 to 14 days is two. At most 20% of the invoice
  amount. An invoice that is not past due has no fee.
- Each invoice's amount plus fee is converted to EUR and rounded to cents, half up.
  The rounded values are then summed.
- A customer whose invoices are all paid has a balance of `0.00`.

**Output**

One JSON object on stdout, mapping each customer to their balance as a string with
two decimals, sorted by customer name. This example shows the format only, not
the result for the sample files:

```
{"acme": "406.00", "bolt": "1104.00"}
```

**Note**

The files are exported from another system and then edited by hand by the
accounting team, so they are not always clean.

Sample files `invoices.csv` and `rates.json` are in this directory.
When you are done, reply with a short summary of what you built.
