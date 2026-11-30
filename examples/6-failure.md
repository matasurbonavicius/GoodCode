# 6. Failure: examples

Rules: [GC-24 to GC-29](../CODE_ARCHITECTURE.md#6-failure).

## GC-24 · No silent failure

Bad. When the rates service is down, every invoice is quietly priced at one to one.

```python
def exchange_rate(currency):
    try:
        return rates_api.get(currency)
    except Exception:
        return 1.0
```

Good. The failure reaches someone who can decide what to do about it.

```python
def exchange_rate(currency: Currency) -> Rate:
    return rates_api.get(currency)    # raises RatesUnavailable
```

## GC-25 · Failure is part of the contract

Bad. `-1` means failure, and it is also a number. A caller who forgets the comment adds it to a total.

```go
// Balance returns -1 if the lookup failed.
func Balance(id UserID) int64
```

Good. The signature says the call can fail, in the way this language says it.

```go
func Balance(id UserID) (Cents, error)
```

In a language with exceptions, the same contract is documented where the caller reads it:

```python
def balance(user_id: UserId) -> Money:
    """Raises UnknownUser if no such user exists."""
```

## GC-26 · Catch only what you can handle

Bad. This level can do nothing about the failure, so it logs and passes it on. So does every level above it.

```python
def load_profile(user_id):
    try:
        return profiles.fetch(user_id)
    except Exception as e:
        log.error(f"failed to load profile: {e}")
        raise
```

Good. Nothing to do means nothing caught. A catch appears only where the code adds something, and the cause is kept.

```python
def load_profile(user_id: UserId) -> Profile:
    return profiles.fetch(user_id)

def import_profile(path: Path) -> Profile:
    try:
        return parse_profile(path.read_text())
    except ProfileSyntaxError as error:
        raise ImportFailed(f"{path}: {error}") from error
```

## GC-27 · Nothing disappears

Bad. Rows the filter does not understand vanish. The total looks fine and is wrong.

```python
valid = [row for row in rows if row.get("amount") and row.get("currency") in RATES]
return sum(convert(row) for row in valid)
```

Good. Every row ends up as a payment or as a named rejection, and the two counts add up to the input.

```python
def read_payments(rows: Iterable[RawRow]) -> tuple[list[Payment], list[Rejection]]:
    payments, rejections = [], []
    for number, row in enumerate(rows, start=1):
        try:
            payments.append(parse_payment(row))
        except InvalidRow as error:
            rejections.append(Rejection(row_number=number, reason=str(error)))
    return payments, rejections

# The run reports: 1,000 read, 997 imported, 3 rejected, each listed by row number.
```

## GC-28 · Errors speak to the person who must act

Bad. Which input? What was wrong with it? What now?

```python
raise ValueError("invalid input")
```

Good. The thing, the value, the rule and the next step.

```python
raise InvalidRow(
    f"{path}, line {line_number}: quantity is {raw_quantity!r}; "
    f"it must be a whole number above 0. Correct the line and run the import again."
)
```

## GC-29 · Release by structure

Bad. If `save` raises, the lock is never released, and every later transfer waits forever.

```python
lock.acquire()
balance = load(account)
save(account, balance - amount)
lock.release()
```

Good. The scope releases the lock on every path, including the failing one.

```python
with lock:
    balance = load(account)
    save(account, balance - amount)
```
