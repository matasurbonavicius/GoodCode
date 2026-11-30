# 2. Structure: examples

Rules: [GC-05 to GC-09](../CODE_ARCHITECTURE.md#2-structure).

## GC-05 · One job per module

Bad. One file, four jobs. A change to the newsletter opens the file that registers users.

```python
# accounts.py
def register(email, password): ...        # accounts
def send_newsletter(subject, body): ...   # marketing
def export_users_csv(path): ...           # reporting
def resize_avatar(image, size): ...       # images
```

Good. Each job has a module that can be described without "and".

```
accounts/register.py      registers a new account
newsletter/send.py        sends one newsletter to its subscribers
reporting/users_csv.py    exports users as CSV
avatars/resize.py         resizes an avatar
```

## GC-06 · Small surface, deep inside

Bad. Everything is public, so callers reach in, and the cache can never be changed again.

```ts
// rates.ts
export const rateCache = new Map<string, number>();
export async function fetchRates(): Promise<void> { /* ... */ }
export function parseRateRow(row: string): [string, number] { /* ... */ }
export function lookup(from: string, to: string): number { /* ... */ }

// invoice.ts
rateCache.set("EUR/USD", 1.1);
```

Good. One function is the whole surface. Fetching, parsing and caching stay inside.

```ts
// rates.ts
export async function convert(amount: Money, to: Currency): Promise<Money> {
  const rate = await rateFor(amount.currency, to);
  return amount.times(rate).in(to);
}

// rateFor, the cache, the fetch and the parser are not exported.
```

## GC-07 · Dependencies point one way

Bad. The pricing rule names the web layer and the database. It cannot run, or be tested, without both.

```python
# pricing/discount.py
from web.session import current_user
from db.models import DiscountRow

def discount(cart):
    user = current_user()
    row = DiscountRow.objects.get(tier=user.tier)
    return cart.total * row.percent / 100
```

Good. The rule takes values. The layer above fetches them and calls down.

```python
# pricing/discount.py: imports nothing from web or db
def discount(cart: Cart, tier: Tier) -> Money:
    return cart.total * tier.discount_rate

# web/checkout.py
price = discount(cart, tiers.load(customer.tier_id))
```

## GC-08 · The tree is the map

Bad. Folders are named for kinds of code. Invoicing is spread over all of them, and `utils` holds whatever did not fit.

```
src/
  controllers/
  models/
  services/
  helpers/
  utils/
```

Good. Folders are named for jobs. Someone asked to fix invoice numbering knows where to look.

```
src/
  heart.py
  invoicing/
    numbering.py
    totals.py
    pdf.py
  shipping/
    zones.py
    labels.py
  payments/
    provider.py
```

## GC-09 · One door to each outside service

Bad. The vendor's package, calls and error types are in every file that takes money.

```python
# checkout.py
import stripe

try:
    stripe.PaymentIntent.create(amount=cents, currency="eur", payment_method=method_id)
except stripe.error.CardError:
    ...

# subscriptions.py, refunds.py, invoices.py: the same again
```

Good. One module speaks to the vendor. Everyone else speaks in the program's own words.

```python
# payments/provider.py: the only file that imports the vendor
def charge(amount: Money, method: PaymentMethodId) -> PaymentId:
    """Raises PaymentDeclined when the card is refused."""
    ...

# checkout.py
payment_id = payments.charge(order.total, order.payment_method)
```
