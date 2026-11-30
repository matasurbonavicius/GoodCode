# 1. One home: examples

Rules: [GC-01 to GC-04](../CODE_ARCHITECTURE.md#1-one-home). The languages vary on purpose. The rules do not.

## GC-01 · One home

Bad. The approval limit is written twice. One day someone raises it in one file.

```python
# checkout.py
if order.total > 500:
    require_approval(order)

# report.py
flagged = [o for o in orders if o.total > 500]
```

Good. The limit and the rule that uses it have one home. Both callers read it.

```python
# orders/approval.py
APPROVAL_LIMIT = Money("500.00", "EUR")

def needs_approval(order: Order) -> bool:
    return order.total > APPROVAL_LIMIT

# checkout.py
if needs_approval(order):
    require_approval(order)

# report.py
flagged = [o for o in orders if needs_approval(o)]
```

## GC-02 · Copies are made by machines

Bad. A type written by hand to mirror a table. It is correct until the next migration.

```ts
// user.ts: remember to update this when schema.sql changes
export interface User {
  id: number;
  email: string;
}
```

Good. The schema is the home. The type is generated, and the build fails if it is stale.

```ts
// db/types.generated.ts
// Written by `npm run gen:types` from schema.sql. Never edited by hand.
export interface User {
  id: number;
  email: string;
  created_at: Date;
}
```

```sh
# ci.sh
npm run gen:types && git diff --exit-code db/types.generated.ts
```

## GC-03 · One owner across systems

Bad. Three systems are written side by side. If the second write fails, they hold two different emails, and nothing says which is right.

```python
def change_email(user_id, email):
    db.users.update(user_id, email=email)
    search_index.update(user_id, email=email)
    crm.set_email(user_id, email)
```

Good. The users store owns the fact. The other two are caches, rebuilt from it.

```python
def change_email(user_id: UserId, email: Email) -> None:
    users.set_email(user_id, email)       # the owner: the only write to this fact
    refresh_user_caches(user_id)

def refresh_user_caches(user_id: UserId) -> None:
    user = users.load(user_id)            # always read from the owner, never from the caller
    search_index.put(user)
    crm.put(user)
```

## GC-04 · Variation is data

Bad. Each country is spread over every function that branches on it. A new country means finding them all.

```python
def shipping_cost(country, weight_kg):
    if country == "DE":
        return 4.90 + 0.50 * weight_kg
    elif country == "FR":
        return 5.90 + 0.60 * weight_kg
    elif country == "LT":
        return 3.90 + 0.40 * weight_kg

def delivery_days(country):
    if country == "DE":
        return 2
    elif country == "FR":
        return 3
    elif country == "LT":
        return 1
```

Good. A country is a row. The code that reads the table never changes.

```python
@dataclass(frozen=True)
class ShippingZone:
    base: Money
    per_kg: Money
    delivery_days: int

ZONES = {
    Country.DE: ShippingZone(eur("4.90"), eur("0.50"), delivery_days=2),
    Country.FR: ShippingZone(eur("5.90"), eur("0.60"), delivery_days=3),
    Country.LT: ShippingZone(eur("3.90"), eur("0.40"), delivery_days=1),
}

def shipping_cost(country: Country, weight: Kilograms) -> Money:
    zone = ZONES[country]
    return zone.base + zone.per_kg * weight
```
