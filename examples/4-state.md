# 4. State: examples

Rules: [GC-14 to GC-18](../CODE_ARCHITECTURE.md#4-state).

## GC-14 · Illegal states cannot be built

Bad. Loading with an error, data together with an error, none of the three: all of these can be built, so all of them must be handled.

```ts
type ReportRequest = {
  loading: boolean;
  data?: Report;
  error?: string;
};
```

Good. A request is exactly one of three cases, and each case has only the fields that belong to it.

```ts
type ReportRequest =
  | { state: "loading" }
  | { state: "loaded"; data: Report }
  | { state: "failed"; error: string };
```

## GC-15 · Lifecycles are state machines

Bad. The lifecycle is implied by three fields. Can a cancelled order be shipped? Read every condition in the codebase to find out.

```python
if order.paid_at and not order.shipped_at and not order.cancelled:
    order.shipped_at = datetime.now()
```

Good. The states and the allowed moves are declared in one place. Any other move is refused.

```python
class Status(Enum):
    NEW = "new"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"

TRANSITIONS = {
    (Status.NEW, Event.PAY): Status.PAID,
    (Status.NEW, Event.CANCEL): Status.CANCELLED,
    (Status.PAID, Event.SHIP): Status.SHIPPED,
    (Status.PAID, Event.CANCEL): Status.CANCELLED,
}

def next_status(status: Status, event: Event) -> Status:
    if (status, event) not in TRANSITIONS:
        raise IllegalTransition(status, event)
    return TRANSITIONS[(status, event)]
```

## GC-16 · Derived, not stored

Bad. `total` must be updated on every change to `items`. One day it is not.

```python
@dataclass
class Cart:
    items: list[Item]
    total: Money
```

Good. The total is worked out from the items, so it cannot disagree with them.

```python
@dataclass(frozen=True)
class Cart:
    items: tuple[Item, ...]

    @property
    def total(self) -> Money:
        return sum((item.price for item in self.items), Money.zero("EUR"))
```

## GC-17 · Mutation stays local

Bad. The caller's list is changed underneath it. Calling the function twice adds tax twice.

```python
def with_tax(lines):
    for line in lines:
        line.price *= 1.21
    return lines
```

Good. The input is left alone. The result is a new list.

```python
def with_tax(lines: Sequence[Line]) -> list[Line]:
    return [replace(line, price=line.price * VAT_RATE) for line in lines]
```

## GC-18 · Shared state has one owner

Bad. A global that two modules write and a third reads. The answer depends on who wrote last.

```python
# context.py
current_tenant = None

# middleware.py
context.current_tenant = request.tenant

# billing.py
context.current_tenant = invoice.tenant

# pricing.py
def price(product):
    return product.base * RATES[context.current_tenant]
```

Good. What a function needs is passed to it. State that really is shared has one module that writes it.

```python
# pricing.py
def price(product: Product, tenant: Tenant) -> Money:
    return product.base * RATES[tenant]

# sessions.py: the only module that touches _sessions
_sessions: dict[SessionId, Session] = {}

def open_session(user: UserId) -> SessionId: ...
def close_session(session_id: SessionId) -> None: ...
def session(session_id: SessionId) -> Session: ...
```
