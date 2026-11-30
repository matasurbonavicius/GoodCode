# 5. Boundaries: examples

Rules: [GC-19 to GC-23](../CODE_ARCHITECTURE.md#5-boundaries).

## GC-19 · Parse at the door

Bad. The raw request goes straight in. A quantity of `"3"`, `-3` or `1e999` is found out later, somewhere else.

```python
def create_order(request):
    body = request.json()
    reserve_stock(body["sku"], body["quantity"])
```

Good. The door turns the request into a typed value, checked for shape and for sense, or rejects it.

```python
@dataclass(frozen=True)
class CreateOrder:
    sku: Sku
    quantity: int

def parse_create_order(body: Mapping[str, object], catalog: Catalog) -> CreateOrder:
    sku = body.get("sku")
    if not isinstance(sku, str) or sku not in catalog:
        raise InvalidRequest(f"sku {sku!r} is not in the catalog")

    quantity = body.get("quantity")
    if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
        raise InvalidRequest(
            f"quantity is {quantity!r}; it must be a whole number from 1 to {MAX_QUANTITY}"
        )

    return CreateOrder(Sku(sku), quantity)
```

## GC-20 · Trust inside

Bad. Every line guards against something the parser already ruled out. The reader is told four things can happen that cannot, and a real bug would come back as zero.

```python
def line_total(line: OrderLine) -> Money:
    if line is None:
        return Money.zero("EUR")
    if line.quantity is None or line.quantity < 0:
        return Money.zero("EUR")
    try:
        return line.price * line.quantity
    except Exception:
        return Money.zero("EUR")
```

Good. An `OrderLine` came through the door, so it has a price and a quantity of at least 1.

```python
def line_total(line: OrderLine) -> Money:
    return line.price * line.quantity
```

Where something is believed impossible but no type says so, it is an assertion that stops the program:

```python
remaining = stock - reserved
assert remaining >= 0, f"reserved {reserved} of {stock}: more than was in stock"
```

## GC-21 · Values carry their meaning

Bad. Three bare primitives. Is the delay in seconds or milliseconds? Nothing stops the two ids being swapped.

```python
def schedule(user: str, job: str, delay: int) -> None: ...

schedule(job_id, user_id, 30)    # runs, and is wrong
```

Good. Each value has a type that says what it is. The swapped call fails the type checker.

```python
def schedule(user: UserId, job: JobId, delay: timedelta) -> None: ...

schedule(user_id, job_id, timedelta(seconds=30))
```

The same idea where units meet:

```rust
struct Meters(f64);
struct Feet(f64);

fn descend_to(altitude: Meters) { /* ... */ }

descend_to(Feet(3000.0));    // does not compile
```

## GC-22 · Never silence the checker

Bad. `any` and an ignore comment switch the checker off exactly where it would have found the typo.

```ts
const user = JSON.parse(body) as any;
// @ts-ignore
sendInvoice(user.adress.email);
```

Good. The unknown value is parsed into a type (GC-19), and the checker does its work.

```ts
const user: User = parseUser(JSON.parse(body));
sendInvoice(user.address.email);
```

When a tool really is wrong, the override is one line wide and says why:

```ts
// eslint-disable-next-line no-await-in-loop -- the bank's API accepts one request at a time
await submit(payment);
```

## GC-23 · Settings name behaviour, not places

Bad. The code knows the names of its environments. What differs between them is hidden in branches like this one, all over the codebase.

```python
if os.environ["ENV"] == "production":
    mailer = SmtpMailer(os.environ["SMTP_URL"])
else:
    mailer = LogMailer()
```

Good. One typed object, checked at startup. The setting names the behaviour, and any environment can turn it on.

```python
@dataclass(frozen=True)
class Config:
    send_real_emails: bool
    smtp_url: Url

# heart.py
config = load_config(os.environ)     # a missing or malformed value stops the program here
mailer = SmtpMailer(config.smtp_url) if config.send_real_emails else LogMailer()
```
