# 3. Flow: examples

Rules: [GC-10 to GC-13](../CODE_ARCHITECTURE.md#3-flow).

## GC-10 · The heart

Bad. Things start wherever someone needed them. To learn what the program does, you read all of it.

```python
# inventory.py, last line of the file
threading.Thread(target=sync_inventory_loop, daemon=True).start()

# reports.py
@scheduler.every(hours=1)
def send_due_reminders(): ...

# signup.py
def create_account(form):
    ...
    queue.enqueue(send_welcome_email, account.id)
```

Good. One file lists everything the program does and what sets it off.

```python
# heart.py
def main() -> None:
    config = load_config(os.environ)
    app = App(config)

    app.route("POST /signup", handle_signup)
    app.route("POST /orders", handle_order)
    app.consume("payments.settled", handle_settlement)
    app.every(hours=1, run=send_due_reminders)
    app.background(sync_inventory_loop)

    app.run()
```

## GC-11 · Decide or do

Bad. One function reads the database, reads the clock, decides the fee and writes. Testing the fee needs a database and a frozen clock.

```python
def apply_late_fee(invoice_id):
    invoice = db.get(invoice_id)
    days_late = (datetime.now().date() - invoice.due).days
    if days_late > 0:
        invoice.total += min(days_late * 2, 50)
        db.save(invoice)
```

Good. The rule is a function of plain values. The step around it loads, calls and saves, and decides nothing.

```python
def late_fee(due: date, today: date) -> Money:
    days_late = max((today - due).days, 0)
    return min(DAILY_LATE_FEE * days_late, LATE_FEE_CAP)

def charge_late_fee(invoice_id: InvoiceId, today: date) -> None:
    invoice = invoices.load(invoice_id)
    fee = late_fee(invoice.due, today)
    invoices.save(invoice.with_fee(fee))
```

`late_fee` is now tested with three dates and no setup.

## GC-12 · No hidden effects

Bad. A function called `validate` also writes to the database and sends an email.

```python
def validate_order(order):
    if not order.lines:
        raise EmptyOrder(order.id)
    order.validated_at = datetime.now()
    db.save(order)
    mailer.send(order.customer.email, "We received your order")
```

Good. Validating only validates. The effects are in the heart's step, where each name says what is coming.

```python
def validate_order(order: Order) -> None:
    if not order.lines:
        raise EmptyOrder(order.id)

def handle_order(order: Order, now: datetime) -> None:
    validate_order(order)
    orders.save(order.validated(at=now))
    mailer.send_order_received(order.customer)
```

## GC-13 · Follow by name

Bad. Which function runs depends on a string. Go-to-definition stops here, and so does a search for callers.

```python
def dispatch(event):
    handler = getattr(handlers, f"on_{event.type}")
    return handler(event)
```

Good. One registry lists every entry by name. Each one can be clicked.

```python
HANDLERS = {
    EventType.PAID: record_payment,
    EventType.SHIPPED: notify_customer,
    EventType.RETURNED: open_refund,
}

def dispatch(event: Event) -> None:
    HANDLERS[event.type](event)
```
