# 7. Readability: examples

Rules: [GC-30 to GC-36](../CODE_ARCHITECTURE.md#7-readability).

## GC-30 · The domain's words

Bad. Four words for one thing. Are a client, a buyer, an account and a user the same? The reader has to find out.

```python
class Client: ...

def get_buyer_orders(user): ...

account_id = order.customer_ref
```

Good. The business says "customer", so the code does, everywhere.

```python
class Customer: ...

def orders_of(customer: Customer) -> list[Order]: ...

customer_id = order.customer_id
```

## GC-31 · Names that tell

Bad. The names say nothing, so each function must be opened to learn what it does.

```python
def process(data, flag): ...

def handle(u): ...

ok = check(order)
```

Good. A function is named for its result or effect, a boolean for its question.

```python
def cancel_unpaid_orders(orders: list[Order], today: date) -> list[Order]: ...

def deactivate(customer: Customer) -> Customer: ...

is_overdue = order.due < today
```

## GC-32 · Top to bottom

Bad. The file opens with small helpers. The point of it is at the bottom.

```python
def _round_half_even(amount): ...
def _format_period(month): ...
def _line_items(subscription, month): ...
def _invoice_for(subscription, month): ...
def run_invoicing(month): ...
```

Good. What the file is, then the entry point, then each piece below the thing that uses it.

```python
"""The monthly invoice run: one invoice for each active subscription."""

def run_invoicing(month: Month) -> list[Invoice]: ...

def invoice_for(subscription: Subscription, month: Month) -> Invoice: ...

def line_items(subscription: Subscription, month: Month) -> list[LineItem]: ...

def round_half_even(amount: Decimal) -> Decimal: ...
```

## GC-33 · Flat functions

Bad. The main path is three levels deep, and each error is far from the condition that causes it.

```python
def shipping_label(order):
    if order.is_paid:
        if order.address.country in SERVED_COUNTRIES:
            if order.weight <= MAX_WEIGHT:
                return make_label(order)
            else:
                raise TooHeavy(order.id, order.weight)
        else:
            raise CountryNotServed(order.id, order.address.country)
    else:
        raise NotPaid(order.id)
```

Good. Special cases leave first. The main path is the last line, at the margin.

```python
def shipping_label(order: Order) -> Label:
    if not order.is_paid:
        raise NotPaid(order.id)
    if order.address.country not in SERVED_COUNTRIES:
        raise CountryNotServed(order.id, order.address.country)
    if order.weight > MAX_WEIGHT:
        raise TooHeavy(order.id, order.weight)

    return make_label(order)
```

## GC-34 · The least powerful construct

Bad. A class with no state, made in order to call one method.

```python
class VatCalculator:
    def __init__(self):
        pass

    def calculate(self, net):
        return net * VAT_RATE

total = VatCalculator().calculate(net)
```

Good. It was a function all along.

```python
def vat(net: Money) -> Money:
    return net * VAT_RATE

total = vat(net)
```

## GC-35 · Comments say why

Bad. The comments repeat the code, record its history and keep dead code alive. The one line that needs explaining has no reason.

```python
# loop over the invoices
for invoice in invoices:
    # add the total
    total += invoice.total

# total = old_total(invoices)
# fixed rounding bug
total = round_half_even(total)
```

Good. One comment, giving the reason the code cannot give.

```python
total = sum_totals(invoices)

# Half-even, because the ledger we reconcile against rounds this way.
# Half-up drifts from it by a cent every few hundred invoices.
total = round_half_even(total)
```

## GC-36 · Call sites read alone

Bad. What do `True`, `False`, `None` and `30` mean? Only the definition knows.

```python
export_report(customers, True, False, None, 30)
```

Good. The call explains itself where it stands.

```python
export_report(
    customers,
    format=ReportFormat.CSV,
    include_inactive=False,
    since=today - timedelta(days=30),
)
```
