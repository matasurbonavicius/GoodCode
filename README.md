<p align="center">
  <img src="assets/hero.svg" width="880" alt="GoodCode, a software engineering standard for AI agents. Tired of slop code? GoodCode forces AI to adhere to strict coding standards. Costs over 2× more, produces the best AI-written code you've seen.">
</p>

**GoodCode forces AI agents to code to a strict standard:** 40 rules, each one checkable. The agent writes to them, reviews against them, and cites the rule behind every finding.

**Measured.** Plain Sonnet: 30 of 30 programs silently accepted nonsense input. With GoodCode: 0 of 30, in functions less than half as long. Costs 2.2× more. [See the benchmark.](#benchmark)

<a id="install"></a>

```
/plugin marketplace add matasurbonavicius/GoodCode
```
```
/plugin install goodcode@goodcode
```

Two prompts in Claude Code, then code as usual. Other agents: it's [one Markdown file](CODE_ARCHITECTURE.md) that [any of them can read](#any-agent).

<p align="center">
  <a href="CODE_ARCHITECTURE.md"><b>The 40 rules</b></a> ·
  <a href="#benchmark"><b>Benchmark</b></a> ·
  <a href="examples/"><b>Examples</b></a> ·
  <a href="#commands"><b>Commands</b></a> ·
  <a href="#any-agent"><b>Any agent</b></a> ·
  <a href="#faq"><b>FAQ</b></a>
</p>

## Watch it work

<p align="center">
  <img src="assets/refactor.svg" width="880" alt="A refund function written by an agent. /goodcode-review marks five of its lines, each with a rule id. Then the function is replaced by the version that follows the standard.">
</p>

Ten lines any agent would happily write, and several ways to lose money quietly. `/goodcode-review` found seven problems (five shown), each with a rule id and a line. You argue about [`GC-24`](CODE_ARCHITECTURE.md#gc-24), not about taste. `/goodcode-refactor` fixes them one by one.

<details>
<summary><b>The same code as text</b></summary>

<br>

Before:

```python
def refund(order_id, amount):
    try:
        order = db.get(order_id)
        if order.status == "paid" or order.status == "shipped":
            if amount > order.total:
                amount = order.total                      # GC-24: quietly cut down
            db.update(order_id, status="refunded", refunded=amount)
            send_email(order.customer, f"Refunded {amount}")
    except Exception:
        pass                                              # GC-24: refund failed? nobody knows
```

After. The rule is a pure, named function. The step around it shows every effect.

```python
# orders/refund.py
REFUNDABLE = {Status.PAID, Status.SHIPPED}

def refund_amount(order: Order, requested: Money) -> Money:
    if order.status not in REFUNDABLE:
        raise NotRefundable(order.id, order.status)
    if requested > order.total:
        raise RefundExceedsTotal(order.id, requested, order.total)
    return requested
```

```python
# heart.py
def handle_refund(command: RefundCommand) -> None:        # parsed at the door
    order = orders.load(command.order_id)
    amount = refund_amount(order, command.amount)
    orders.save(order.refunded(amount))
    mailer.send_refund_issued(order.customer, amount)
```

`refund_amount` is now tested with three values and no database, and every way it can fail has a name.

</details>

## Benchmark

Claude Sonnet wrote three small programs, ten times each, under five prompts. Every program then got inputs that make no sense: an invoice for `NaN` euros, a shift that ends before it starts, a team that plays itself.

<p align="center">
  <img src="assets/benchmark.svg" width="880" alt="Benchmark results, one row per prompt. Plain Sonnet: 30 of 30 programs had a silent bad input, longest function 50 lines, $0.07 per program. With a do-better prompt: 30 of 30, 24.5 lines, $0.07. With one line of advice: 1 of 30, 57 lines, $0.08. With two of GoodCode's 40 rules pasted in on their own: 0 of 30, 37 lines, $0.09. With GoodCode: 0 of 30, 21.5 lines, $0.15.">
</p>

- **Plain Sonnet:** all 30 programs used nonsense input and said nothing.
- **"Do better" prompt:** same. 30 of 30.
- **One line of advice, or two of our rules:** stopped it (1 and 0 of 30), with longer, more nested code.
- **GoodCode:** stopped it in all 30, with the shortest functions. It costs 2.2× more.

Example: an exchange rate mistyped as `-0.92`. The right total is 146.00.

```console
$ python3 outstanding.py invoices.csv rates.json          # plain Sonnet
{"zeta": "54.00"}

$ python3 outstanding.py invoices.csv rates.json          # with GoodCode
error: rates.json: rate for USD is '-0.92'; it must be a number above 0
```

> [!NOTE]
> A small benchmark: one model, three small programs, and we wrote both the standard and the test. Everything is in [`benchmark/`](benchmark/), with the full numbers and what it does not prove.

## Why not just tell it to write clean code?

<p align="center">
  <img src="assets/compare.svg" width="880" alt="Left: what most prompts tell an agent, such as write clean code, handle errors properly, think like a senior engineer. Nobody can check it. Right: GoodCode rule GC-24 with its check. Anyone can check it.">
</p>

Most prompt packs and agent plugins change how the agent talks, or tell it to try harder: be senior, be careful, no slop. That's advice, and advice is slop in prompt form. It names no behaviour, so nobody can check it. Not you, not a reviewer, not the agent.

We measured it: second row of the chart. The do-better prompt left all 30 programs silently accepting bad input, same as saying nothing. What worked was the sentence that named a behaviour.

A GoodCode rule is built to be checked:

> ### GC-20 · Trust inside
>
> Past the door, code trusts what the parser and the types guarantee. Nothing checks again, and nothing guards against what cannot happen. A condition that is believed impossible, but that no type guarantees, is an assertion that stops the program, never a branch that carries on.
>
> - **Why.** A needless check tells the reader the case can happen. The reader believes it, and so does the next author, who adds another. And a guard that quietly copes with the impossible hides the bug that made it possible.
> - **Check.** For each check inside the program (a test for null, a test of type, a catch), name a real input that sets it off. If there is none, the check is removed or becomes an assertion.

Most rules also carry a **Yields** line: when the rule gives way. A standard that admits its exceptions is one you can argue with.

## Commands

| Command | What it does |
|---|---|
| `/goodcode` | **Writes** to the standard. Looks for what already exists before adding anything, and ends by citing the rules it relied on. Loads by itself on coding tasks. |
| `/goodcode-review` | **Reviews** against it. Every finding has a rule id, a file and a line, most severe first. Defaults to your uncommitted diff; also takes `staged`, `branch`, a path, a PR link or `repo`. Changes nothing. |
| `/goodcode-refactor` | **Fixes** findings one at a time, tests between each. Asks before any fix that changes behaviour. |
| `/goodcode-trace` | **Traces** one behaviour from entry point to last effect, and marks where the trail gets hard to follow. For debugging and unfamiliar code. Changes nothing. |

GoodCode works with your codebase. Where the standard and existing code disagree, the agent matches the code and names the rule it departs from. You decide.

## The 40 rules

Eight chapters. Full text, with a why and a check per rule: [`CODE_ARCHITECTURE.md`](CODE_ARCHITECTURE.md). Bad and good code for every rule: [`examples/`](examples/).

| # | Chapter | In one line |
|---|---|---|
| 1 | [**One home**](CODE_ARCHITECTURE.md#1-one-home) | Every fact is written once. |
| 2 | [**Structure**](CODE_ARCHITECTURE.md#2-structure) | Each module does one job, hides how, and depends in one direction. |
| 3 | [**Flow**](CODE_ARCHITECTURE.md#3-flow) | The whole flow is visible in one place. Deciding is kept apart from doing. |
| 4 | [**State**](CODE_ARCHITECTURE.md#4-state) | As little state as possible, and no way to build a state that makes no sense. |
| 5 | [**Boundaries**](CODE_ARCHITECTURE.md#5-boundaries) | Input is checked once, at the door. Inside, every value says what it is. |
| 6 | [**Failure**](CODE_ARCHITECTURE.md#6-failure) | Nothing turns a failure into silence. |
| 7 | [**Readability**](CODE_ARCHITECTURE.md#7-readability) | A stranger understands any file in one pass. |
| 8 | [**Restraint**](CODE_ARCHITECTURE.md#8-restraint) | The best code is the code that isn't there. |

<details>
<summary><b>All 40 rules</b></summary>

<br>

**1. One home**

- [`GC-01`](CODE_ARCHITECTURE.md#gc-01) One home
- [`GC-02`](CODE_ARCHITECTURE.md#gc-02) Copies are made by machines
- [`GC-03`](CODE_ARCHITECTURE.md#gc-03) One owner across systems
- [`GC-04`](CODE_ARCHITECTURE.md#gc-04) Variation is data

**2. Structure**

- [`GC-05`](CODE_ARCHITECTURE.md#gc-05) One job per module
- [`GC-06`](CODE_ARCHITECTURE.md#gc-06) Small surface, deep inside
- [`GC-07`](CODE_ARCHITECTURE.md#gc-07) Dependencies point one way
- [`GC-08`](CODE_ARCHITECTURE.md#gc-08) The tree is the map
- [`GC-09`](CODE_ARCHITECTURE.md#gc-09) One door to each outside service

**3. Flow**

- [`GC-10`](CODE_ARCHITECTURE.md#gc-10) The heart
- [`GC-11`](CODE_ARCHITECTURE.md#gc-11) Decide or do
- [`GC-12`](CODE_ARCHITECTURE.md#gc-12) No hidden effects
- [`GC-13`](CODE_ARCHITECTURE.md#gc-13) Follow by name

**4. State**

- [`GC-14`](CODE_ARCHITECTURE.md#gc-14) Illegal states cannot be built
- [`GC-15`](CODE_ARCHITECTURE.md#gc-15) Lifecycles are state machines
- [`GC-16`](CODE_ARCHITECTURE.md#gc-16) Derived, not stored
- [`GC-17`](CODE_ARCHITECTURE.md#gc-17) Mutation stays local
- [`GC-18`](CODE_ARCHITECTURE.md#gc-18) Shared state has one owner

**5. Boundaries**

- [`GC-19`](CODE_ARCHITECTURE.md#gc-19) Parse at the door
- [`GC-20`](CODE_ARCHITECTURE.md#gc-20) Trust inside
- [`GC-21`](CODE_ARCHITECTURE.md#gc-21) Values carry their meaning
- [`GC-22`](CODE_ARCHITECTURE.md#gc-22) Never silence the checker
- [`GC-23`](CODE_ARCHITECTURE.md#gc-23) Settings name behaviour, not places

**6. Failure**

- [`GC-24`](CODE_ARCHITECTURE.md#gc-24) No silent failure
- [`GC-25`](CODE_ARCHITECTURE.md#gc-25) Failure is part of the contract
- [`GC-26`](CODE_ARCHITECTURE.md#gc-26) Catch only what you can handle
- [`GC-27`](CODE_ARCHITECTURE.md#gc-27) Nothing disappears
- [`GC-28`](CODE_ARCHITECTURE.md#gc-28) Errors speak to the person who must act
- [`GC-29`](CODE_ARCHITECTURE.md#gc-29) Release by structure

**7. Readability**

- [`GC-30`](CODE_ARCHITECTURE.md#gc-30) The domain's words
- [`GC-31`](CODE_ARCHITECTURE.md#gc-31) Names that tell
- [`GC-32`](CODE_ARCHITECTURE.md#gc-32) Top to bottom
- [`GC-33`](CODE_ARCHITECTURE.md#gc-33) Flat functions
- [`GC-34`](CODE_ARCHITECTURE.md#gc-34) The least powerful construct
- [`GC-35`](CODE_ARCHITECTURE.md#gc-35) Comments say why
- [`GC-36`](CODE_ARCHITECTURE.md#gc-36) Call sites read alone

**8. Restraint**

- [`GC-37`](CODE_ARCHITECTURE.md#gc-37) Build what was asked
- [`GC-38`](CODE_ARCHITECTURE.md#gc-38) Abstraction is earned
- [`GC-39`](CODE_ARCHITECTURE.md#gc-39) Use what is there
- [`GC-40`](CODE_ARCHITECTURE.md#gc-40) Finish the change

</details>

### The shape they add up to

```mermaid
flowchart LR
    world(["Outside world<br/>users · files · APIs · the clock"])
    door["<b>The door</b><br/>parse once, or reject<br/><i>GC-19</i>"]
    heart["<b>The heart</b><br/>the whole flow in one place<br/><i>GC-10</i>"]
    logic["<b>Logic</b><br/>values in, values out<br/><i>GC-11</i>"]
    effects["<b>Effects</b><br/>named, in plain sight<br/><i>GC-12</i>"]

    world -- "raw data" --> door
    door -- "typed values" --> heart
    heart -- "asks" --> logic
    logic -- "decisions" --> heart
    heart -- "runs" --> effects
    effects --> world
    door -. "bad input: a clear error, never silence (GC-24)" .-> world
```

Data is checked once on the way in. The middle only calculates, so you test it by calling it. Everything the program does to the world starts from one file you read top to bottom.

## Any agent

The plugin is a convenience. The standard is one Markdown file, no dependencies.

| Agent | How |
|---|---|
| **Claude Code** | The plugin, [above](#install). |
| **Codex, Cursor, Gemini CLI, Copilot, others** | Put [`CODE_ARCHITECTURE.md`](CODE_ARCHITECTURE.md) in your repository and add one line to the file your agent reads (`AGENTS.md`, a Cursor rule, `GEMINI.md`, `copilot-instructions.md`): *Before writing code, read CODE_ARCHITECTURE.md and follow it. Cite the rule id for every review finding.* |
| **People** | Link a rule in a PR comment. Every rule has an anchor: [`CODE_ARCHITECTURE.md#gc-24`](CODE_ARCHITECTURE.md#gc-24). |

Benchmarked on Claude Sonnet only.

## FAQ

<details>
<summary><b>Which languages?</b></summary>
<br>
All of them. The rules name ideas, not syntax. "Failure is part of the contract" holds for a <code>Result</code>, an error value and an exception alike. The examples are in Python, TypeScript, Rust and Go. The benchmark tasks are in Python and JavaScript.
</details>

<details>
<summary><b>Does it slow the agent down?</b></summary>
<br>
Yes. In the benchmark: 2.2× the cost per program ($0.15 against $0.07) and about 45% longer (31 seconds against 22), mostly reading the standard. Those were tiny tasks, where that reading is most of the work. Larger ones aren't measured yet.
</details>

<details>
<summary><b>What about tests, security and performance?</b></summary>
<br>
Standards of their own, left out on purpose. GoodCode is about one thing: code a stranger can read, trust and change. It happens to be easy to test, because the logic is pure and the effects are in plain sight.
</details>

<details>
<summary><b>Aren't some of these rules wrong for my case?</b></summary>
<br>
Probably, which is why most rules have a <b>Yields</b> line naming the cases where they give way. If your case is not there and should be, <a href="https://github.com/matasurbonavicius/GoodCode/issues">open an issue</a>.
</details>

<details>
<summary><b>Isn't 40 rules a lot?</b></summary>
<br>
Good code meets most of them without trying. The rules are there for the moment it doesn't, so that the reviewer can point at something better than a feeling.
</details>

<details>
<summary><b>Will it rewrite my codebase?</b></summary>
<br>
No. New code follows the standard. Where your existing code disagrees, the agent matches your code, names the rule, and leaves the decision to you.
</details>

## Contributing

The best contribution is a rule that is wrong. Open an issue with the code where following the rule made things worse. If the case is real, it goes into that rule's Yields line, or the rule goes.

The second best is a benchmark task we would lose. [`benchmark/`](benchmark/) says how to add one.

## License

[MIT](LICENSE).

<p align="center">
  <sub>Every fact once. Including this one.</sub>
</p>
