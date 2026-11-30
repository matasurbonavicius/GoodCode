# 8. Restraint: examples

Rules: [GC-37 to GC-40](../CODE_ARCHITECTURE.md#8-restraint).

## GC-37 · Build what was asked

Bad. Six options, and every caller in the codebase writes `send_welcome(user)`.

```python
def send_welcome(user, template="welcome", channel="email", retries=3,
                 dry_run=False, hooks=None, locale=None):
    ...
```

Good. The function does the one thing that is needed. An option arrives with the first caller that needs it.

```python
def send_welcome_email(user: User) -> None:
    ...
```

## GC-38 · Abstraction is earned

Bad. An interface, an implementation and a factory, around one way of finding a user.

```ts
interface IUserRepository {
  find(id: UserId): Promise<User>;
}

class UserRepositoryImpl implements IUserRepository {
  async find(id: UserId): Promise<User> { /* ... */ }
}

class UserRepositoryFactory {
  static create(): IUserRepository {
    return new UserRepositoryImpl();
  }
}
```

Good. One function. The interface can be drawn when a second real implementation exists, and it will then be drawn from two examples instead of one.

```ts
export async function findUser(id: UserId): Promise<User> { /* ... */ }
```

## GC-39 · Use what is there

Bad. The change adds a second money formatter and a second date library, because nobody looked.

```python
import pendulum                             # the codebase uses datetime everywhere

def format_eur(amount):                     # money/format.py already has format_money()
    return f"€{amount:,.2f}"
```

Good. The existing helper is used the way the rest of the code uses it.

```python
from datetime import date
from money.format import format_money

label = format_money(invoice.total)
```

## GC-40 · Finish the change

Bad. The replacement was started and never finished. There are now two of everything, and a flag nobody will turn off.

```python
def get_user_v2(user_id): ...

def get_user(user_id):                      # deprecated, kept for compatibility
    return get_user_v2(user_id)

USE_NEW_PRICING = True

def price(cart):
    if USE_NEW_PRICING:
        return new_price(cart)
    return legacy_price(cart)
```

Good. The same change renames, updates every caller and deletes the old path.

```python
def get_user(user_id: UserId) -> User: ...

def price(cart: Cart) -> Money: ...
```
