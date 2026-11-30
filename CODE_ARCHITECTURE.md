# GoodCode

**The standard for code a stranger can read, trust and change.**

Good code is not a matter of taste. It has properties that can be checked: every fact is written once, each module does one job, the whole flow is visible in one place, state cannot go wrong quietly, input is checked at the door, no failure is silent, a stranger reads any file in one pass, and nothing is there that isn't needed.

This document states those properties as 40 rules. Each rule says what to do, why, how to check it, and when it gives way.

## How to use this standard

**Scope.** Any program, in any language, of any size. A named construct means the idea, not one language's syntax. Testing, security and performance are standards of their own and are not covered here. GoodCode makes code easy to test, secure and speed up. It does not do those jobs.

**Rules.** Every rule has four parts.

| Part | What it gives |
|---|---|
| Rule | What the code must be like. |
| Why | What goes wrong without it. |
| Check | How a reviewer, human or machine, tells whether the rule is met. |
| Yields | The only cases where the rule gives way. A rule without this part has none. |

**Evidence.** A rule is met only by evidence someone else can check. A rule with nothing to apply to is *not applicable*, never *met*. Rules are read for their purpose: getting around the wording of a rule breaks the rule.

**Exceptions.** An exception is taken out loud: the commit, review or comment names the rule and the reason. An unwritten exception does not exist.

**Order.** When two rules pull against each other, the earlier of these wins: correct, traceable, one home, simple, short. A wrong answer is the worst outcome. An answer nobody can explain is next. Saving a few lines comes last.

**Existing code.** The standard says where code should end up. It is not permission to rewrite what is there. New code follows the standard. Where the standard and the surrounding code disagree, the new code matches its surroundings (GC-39) and the disagreement is reported, so that someone can decide to fix it everywhere at once.

**Ids.** A rule is cited by its id, such as `GC-24`. An id never changes and is never reused. A retired rule leaves a gap.

### Contents

| # | Chapter | In one line | Rules |
|---|---|---|---|
| 1 | [One home](#1-one-home) | Every fact is written once. | GC-01 to GC-04 |
| 2 | [Structure](#2-structure) | Each module does one job, hides how, and depends in one direction. | GC-05 to GC-09 |
| 3 | [Flow](#3-flow) | The whole flow is visible in one place. Deciding is kept apart from doing. | GC-10 to GC-13 |
| 4 | [State](#4-state) | As little state as possible, and no way to build a state that makes no sense. | GC-14 to GC-18 |
| 5 | [Boundaries](#5-boundaries) | Input is checked once, at the door. Inside, every value says what it is. | GC-19 to GC-23 |
| 6 | [Failure](#6-failure) | Nothing turns a failure into silence. | GC-24 to GC-29 |
| 7 | [Readability](#7-readability) | A stranger understands any file in one pass. | GC-30 to GC-36 |
| 8 | [Restraint](#8-restraint) | The best code is the code that isn't there. | GC-37 to GC-40 |

Every rule has a bad and a good example in [`examples/`](examples/), one file per chapter.

### Terms

| Term | Meaning |
|---|---|
| Fact | One piece of knowledge the program holds: a limit, a list of statuses, a formula, a schema, a default. |
| Home | The one place a fact is written. Every other appearance is read or generated from it. |
| Module | A unit of code with a name and a contract: a file, a package, a service. |
| Contract | What a module promises its callers: what goes in, what comes out, how it fails. |
| Domain | The subject the program is about (invoicing, compilers, flight control) and the words its people use. |
| Outside world | Everything the program does not control: users, files, networks, databases, other systems, the clock, randomness, the environment. |
| Effect | Anything a function does beyond returning a value: a write, a send, a spawn, a change to shared state. |
| Door | A point where data from the outside world enters the program. |
| Heart | The one place that shows a program's whole flow (GC-10). |
| The walk | Following one event from its entry point to its last effect by reading names alone (GC-13). |

---

## 1. One home

> Every fact is written once.

If a fact is written in two places, the two will one day disagree, and nobody will know which one is true. So every fact lives in one place, and everything else reads it from there. This is the oldest rule in software and still the one most often broken, because the second copy is always the quickest thing to write.

Examples: [`examples/1-one-home.md`](examples/1-one-home.md)

<a id="gc-01"></a>
### GC-01 · One home

Every fact is written in exactly one place: a limit, a list of statuses, a formula, a schema, a default. Everything else reads it from there.

- **Why.** Two copies drift apart. The bug that follows is not in either copy. It is in the gap between them, where nobody looks.
- **Check.** Pick a fact and change it. The change is one edit in one place. A search for its value or its logic finds no second copy.
- **Yields.** Code that looks alike but would change for different reasons is two facts, not one. Leave it as two. A wrong merge costs more than a copy.

<a id="gc-02"></a>
### GC-02 · Copies are made by machines

Where a copy must exist (types for a database schema, a client for an API, one constant in two languages, the documentation of a command), it is generated from the home, or a test fails the moment it drifts. No copy is kept in step by hand. A generated file is never edited.

- **Why.** Keeping copies in step by hand works until the day someone forgets, and nothing announces that day.
- **Check.** For each copy, name the command that regenerates it or the test that fails when it is stale.

<a id="gc-03"></a>
### GC-03 · One owner across systems

When the same fact lives in more than one store or service, one of them is named the owner. The others are caches: refreshed from the owner, never written directly.

- **Why.** Two writers make two truths. Once they differ, there is no way to say which is right.
- **Check.** Each such fact has exactly one write path, and it leads to the owner. Any cache can be deleted and rebuilt from the owner.

<a id="gc-04"></a>
### GC-04 · Variation is data

Cases that differ only in their values are rows in a table, read by one piece of code. A new customer, format or region is a new row, not a new branch.

- **Why.** A chain of branches on a name spreads each case across every function that branches. A table shows all cases side by side, and a new case cannot miss a spot.
- **Check.** Adding the next case changes data only. No two functions branch over the same list of names.
- **Yields.** Cases that differ in behaviour, not in values, are separate functions. Two cases are an `if`, not a table.

---

## 2. Structure

> Each module does one job, hides how it does it, and depends in one direction.

Think of a building with floors. Upper floors stand on lower ones, never the other way round, so a lower floor can be understood without knowing what is built on it. Each room has one purpose and a door, and nobody enters through the wall. The folder tree is the building directory: a stranger finds a thing by its name instead of by searching.

Examples: [`examples/2-structure.md`](examples/2-structure.md)

<a id="gc-05"></a>
### GC-05 · One job per module

A module does one job, which can be said in one sentence without "and". What changes together lives together. What changes apart lives apart.

- **Why.** When a job is spread over many places, every change is a hunt, and every hunt misses something.
- **Check.** Name the most common kind of change to this code: it touches one module. Removing a feature means deleting its folder and a line or two elsewhere.
- **Yields.** Split by job, never by length. A long file with one job is one module.

<a id="gc-06"></a>
### GC-06 · Small surface, deep inside

A module offers a small contract and hides a lot behind it. Callers use what is offered and never reach inside.

- **Why.** Everything a module exposes is a promise someone will come to rely on. What stays hidden can be changed freely.
- **Check.** List what the module makes public. Each item is used from outside, and nothing outside uses anything else. The inside could be rewritten without touching a caller.

<a id="gc-07"></a>
### GC-07 · Dependencies point one way

Dependencies form layers and point downward. There are no cycles. The code that holds the logic never names the code that delivers it: no database, no framework, no screen.

- **Why.** A module that depends only downward can be understood, tested and replaced without the floors above it. Two modules in a cycle are one module with two names.
- **Check.** Draw the import graph. It has no cycles, and the core logic imports nothing that touches the outside world.

<a id="gc-08"></a>
### GC-08 · The tree is the map

Folders and files are named for the job they do in the domain. There is no catch-all: no `utils`, `helpers`, `common`, `misc` or `shared`.

- **Why.** A catch-all has no job, so everything fits in it. It grows without limit, and in the end everything depends on it.
- **Check.** Ask where a thing lives. The first place a newcomer would look is the right one. Each file's name predicts what is in it.
- **Yields.** Where a framework fixes the layout, follow the framework.

<a id="gc-09"></a>
### GC-09 · One door to each outside service

Each outside service (a payment provider, a model API, a message broker, a database) is spoken to from one module of your own. The rest of the code speaks your module's language, not the vendor's.

- **Why.** Vendors change their interfaces, limits and prices. Behind one door, that is a change to one module. The door is also the one place for timeouts, retries and a stand-in for tests.
- **Check.** Search for the vendor's package name: every import is in one module. The vendor's types and errors do not appear in signatures outside it.
- **Yields.** The language, its standard library and the framework the program is built on are the ground it stands on. They are not wrapped.

---

## 3. Flow

> The whole flow is visible in one place. Deciding is kept apart from doing.

Code that only works something out is easy: give it values, look at the answer. Code that reads, decides, writes and sends in one go can only be understood by running the world around it. So the deciding is kept apart from the doing. And the flow itself (what runs, in what order, what feeds what) is kept in one place, the heart, instead of being scattered through calls deep inside the program. Open the heart and you see the whole machine.

Examples: [`examples/3-flow.md`](examples/3-flow.md)

<a id="gc-10"></a>
### GC-10 · The heart

Each program has one place that shows its whole flow: what starts, in what order, what feeds what. Every task, queue, schedule, subscription and route is started or registered there, and only there.

- **Why.** Without a heart, the only way to learn what a program does is to run it and watch.
- **Check.** Open the heart. From that file alone, list everything the program does and what sets each thing off. Then search the rest of the code for anything started elsewhere: a spawned task, a timer, a subscription, work put on a queue.
- **Yields.** Where a framework owns the main loop, the heart is the place you register with it. A large program has hearts inside hearts: each subsystem has its own, and appears as one line in its parent's.

<a id="gc-11"></a>
### GC-11 · Decide or do

A function either works something out or touches the outside world, never both. Logic takes values and returns values. The clock, randomness, the environment and global state are the outside world: logic receives them as arguments.

- **Why.** A function that only calculates is tested by calling it, and it gives the same answer every time, which is what makes a bug reproducible. A function that also reads and writes must have the world faked around it.
- **Check.** Every decision the domain cares about can be tested with plain values: no fake, no mock, no patched clock. A function that touches the outside world decides nothing beyond its own mechanics. A function that puts steps in order decides nothing at all: a decision found there is a missing function.
- **Yields.** A hot path where the split costs measured performance, with a comment saying so.

<a id="gc-12"></a>
### GC-12 · No hidden effects

What a function changes, beyond the value it returns, shows in its name. Deep code returns results, or describes what should happen. The heart and its steps make it happen. Loading a module does nothing.

- **Why.** A function called `validate` that also sends an email is the bug nobody looks for, because nothing says it is there.
- **Check.** For each write, send, spawn or queued job, read the names on the path from the heart down to it: each says an effect is coming. Importing any module, on its own, changes nothing and contacts nothing.
- **Yields.** Logs and metrics are effects everyone expects. They need no announcing.

<a id="gc-13"></a>
### GC-13 · Follow by name

Every call can be followed to the code that runs by reading names. Behaviour is not attached from somewhere unseen: no handler found by a naming convention, no dispatch on a string built at run time, no patching of another module's functions, no hook that quietly changes what a call does.

- **Why.** A reader has only the names. If the names do not lead to the code, the reader needs a debugger, and so does every tool and every agent.
- **Check.** The walk. Pick one event and go from its entry point to its last effect using go-to-definition alone. Every hop lands on the code that will run.
- **Yields.** Where choosing at run time is the job (a router, a plugin system), the choice goes through one registry that lists every entry by name. An interface is a name too, provided its implementations can be listed.

---

## 4. State

> As little state as possible, in as few hands as possible, and no way to build a state that makes no sense.

Most bugs are state bugs: a value that changed when nobody was looking, two fields that disagree, a combination nobody planned for. The less state there is, and the fewer places that can change it, the less can go wrong. The best check on state is the one that never has to run, because the bad state could not be written down in the first place.

Examples: [`examples/4-state.md`](examples/4-state.md)

<a id="gc-14"></a>
### GC-14 · Illegal states cannot be built

Data is shaped so that a combination that must never happen cannot be written down: one value that is exactly one of several cases, not a set of flags and optional fields that are supposed to agree. A type's own rules are enforced when a value is created, so every value that exists is valid.

- **Why.** A state that cannot exist needs no check, no test and no bug report.
- **Check.** For each type, try to build a value that makes no sense: loading and failed at once, a shipped order with no address. If it can be built, the type is wrong.
- **Yields.** Where the language cannot express the shape cheaply, a constructor that refuses the bad combination does the job, and nothing sets the fields from outside.

<a id="gc-15"></a>
### GC-15 · Lifecycles are state machines

Anything that moves through stages has its states declared and its transitions named, in one place. The current state is read from one field. A move that is not declared is refused.

- **Why.** A lifecycle left implicit lives in scattered conditions such as "paid and not shipped and not cancelled". Nobody can list its states or say which moves are allowed.
- **Check.** List the states and the allowed moves from one place in the code. Find every write to the state: each goes through a declared transition. Nothing works the state out from other fields.
- **Yields.** Two states are a boolean.

<a id="gc-16"></a>
### GC-16 · Derived, not stored

A value that can be worked out from other values is worked out when needed, not stored beside them.

- **Why.** A stored total is a second home for a fact. It is right until the day someone updates the items and not the total.
- **Check.** For each stored field, ask whether the others determine it. If they do, it is not stored.
- **Yields.** When working it out is too slow, and that has been measured, the stored copy is a cache: named as one, written by one function, rebuildable from its source (GC-03).

<a id="gc-17"></a>
### GC-17 · Mutation stays local

By default, a value does not change after it is created. A function does not change what it was given: it returns a new value. Where mutation is used, it stays inside the function that created the thing.

- **Why.** If any holder of a value may change it, every reader has to know about every holder.
- **Check.** No function changes its arguments. Data that crosses a module's boundary is immutable or a copy.
- **Yields.** In-place work on large data where copying costs measured performance. The name or signature then says so, and no caller is surprised.

<a id="gc-18"></a>
### GC-18 · Shared state has one owner

State that outlives a call and can be reached from more than one place (a global, a singleton, a cache, anything shared between threads or tasks) belongs to one module. Only the owner writes it. Everyone else asks the owner. Functions are handed what they need as arguments and do not reach for it.

- **Why.** With one writer, "who changed this?" has one answer, and the order of concurrent changes is settled in one place.
- **Check.** Search for writes to each piece of shared state: all of them are in the owner. No function reads a global that could have been passed to it.

---

## 5. Boundaries

> Input is checked once, at the door. Inside, every value says what it is.

Outside the program nothing is known. Inside, everything should be. Data is checked once, at the door, for shape and for sense. After that, every value carries what it is (litres, euros, a valid account) and the code inside trusts it instead of guessing. The two halves depend on each other: a strict door is what lets the inside be simple.

Examples: [`examples/5-boundaries.md`](examples/5-boundaries.md)

<a id="gc-19"></a>
### GC-19 · Parse at the door

Everything from the outside world (user input, a file, a request, an environment variable, a stored row, another system's reply, a model's output) is turned once, where it enters, into a typed value, or rejected with a clear error. Parsing checks sense as well as shape: emptiness, range, sign, finiteness, duplicates, references to things that do not exist.

- **Why.** Bad data that gets in does not fail at the door. It fails later, far away, in code that had nothing to do with it.
- **Check.** For each door, find the parser. Raw data (an untyped map, a bare string, a decoded blob) does not travel past it. Feed the door values with the right shape and no sense, such as a blank name, a negative quantity, a not-a-number or a duplicate key: each is rejected there.

<a id="gc-20"></a>
### GC-20 · Trust inside

Past the door, code trusts what the parser and the types guarantee. Nothing checks again, and nothing guards against what cannot happen. A condition that is believed impossible, but that no type guarantees, is an assertion that stops the program, never a branch that carries on.

- **Why.** A needless check tells the reader the case can happen. The reader believes it, and so does the next author, who adds another. And a guard that quietly copes with the impossible hides the bug that made it possible.
- **Check.** For each check inside the program (a test for null, a test of type, a catch), name a real input that sets it off. If there is none, the check is removed or becomes an assertion.

<a id="gc-21"></a>
### GC-21 · Values carry their meaning

What a value is lives in its type, not in the reader's memory: its unit, its currency, what kind of id it is, whether it has been validated. Two things that must never be mixed up have different types.

- **Why.** Is `amount: float` euros or cents? Whose id is `id: string`? The checker cannot catch what the type does not say.
- **Check.** Read the signatures alone. The unit and kind of every parameter are clear. Swapping two arguments with different meanings fails the checker. Things with structure (money, dates, ids, paths, addresses) are not passed around as bare strings or numbers.
- **Yields.** Where the language makes such types costly, the name carries the meaning: `timeout_ms`, `price_cents`.

<a id="gc-22"></a>
### GC-22 · Never silence the checker

The compiler, the type checker and the linter are not switched off, cast around or told to ignore a line. Where a tool really is wrong, the override covers the smallest possible scope and carries a comment saying why it is safe.

- **Why.** Every silenced warning is a place where the tools have stopped helping, and silence spreads: one untyped value makes everything it touches untyped.
- **Check.** Search for the language's escape hatches: untyped values, unchecked casts, ignore comments, unsafe blocks. Each has its reason beside it, or does not exist.

<a id="gc-23"></a>
### GC-23 · Settings name behaviour, not places

Configuration is one typed object, read and checked once at startup. Code branches on a setting that names a behaviour, such as `send_real_emails`, never on the name of an environment, such as `if env == "production"`.

- **Why.** A branch on an environment's name hides what actually differs between environments, can only be tried in that environment, and has to be hunted down when a new environment appears.
- **Check.** Search the code for environment names: there are none outside the files that define each environment. Nothing below startup reads the environment. A missing or malformed setting stops the program when it starts, not when the setting is first used.

---

## 6. Failure

> Nothing turns a failure into silence.

A crash is cheap: someone sees it and fixes it. A silence is expensive: a swallowed error, a dropped record, a value quietly pulled into range, and the program carries on and produces a wrong result that people rely on. Every failure is loud, every input is accounted for, and every message is written for the person who will have to act on it.

Examples: [`examples/6-failure.md`](examples/6-failure.md)

<a id="gc-24"></a>
### GC-24 · No silent failure

A failure is reported where it is found. It is never swallowed, replaced with a default, or quietly clamped into range.

- **Why.** A fallback turns "it broke" into "it gave a wrong answer", and a wrong answer travels much further than a crash before anyone notices.
- **Check.** Search for empty catch blocks, catches of everything, defaults used when a value is missing, and limits forced onto input. For each one, ask what the caller learns when things go wrong. "Nothing" is a finding.
- **Yields.** A default that is the domain's own rule ("no discount code means no discount") is a rule, named and written where the rule lives. A default used because something broke is not.

<a id="gc-25"></a>
### GC-25 · Failure is part of the contract

How a function can fail is as visible to its caller as what it returns, in the way the language provides: a result type, an error value, a declared or documented exception. A codebase picks one way and keeps to it. Failure is never a special value hidden among normal ones: `-1`, `null`, an empty string, an empty list.

- **Why.** A caller can only deal with a failure it knows about. A special value looks like data, and travels on as data.
- **Check.** From signatures and documentation alone, list the ways each public function can fail. No caller compares a result with a magic value to find out whether the call worked. Where absence is normal, it is an explicit optional, not a failure.

<a id="gc-26"></a>
### GC-26 · Catch only what you can handle

An error is caught only by code that can do something about it: recover, retry, add what it knows and pass the error on, or report it at the top. Everywhere else, errors pass through untouched. Adding context never loses the original cause. Errors are turned into replies for users in one place.

- **Why.** Catch, log and re-raise at every level gives five log lines for one failure, and hides which level was meant to deal with it. A catch of everything catches the bugs along with the failures.
- **Check.** For each catch, name what it does other than log. Each names the kinds of error it expects. One place at the top turns errors into replies and exit codes.
- **Yields.** The top of a program or of a task catches everything, in order to report it and to decide whether one item stops or the whole run does.

<a id="gc-27"></a>
### GC-27 · Nothing disappears

Every item that comes in is processed, or rejected by name. The counts add up: in equals out plus rejected. Whether one bad item stops the whole run or only itself is decided and written down.

- **Why.** A filter that drops the rows it does not understand gives a total that is wrong by an amount nobody can find.
- **Check.** For each loop, filter and join over input, ask where an item that does not match goes. It lands in a result, in a list of rejections, or in an error. Run a batch with one bad item and find that item in the output.
- **Yields.** A filter that is the purpose ("active users only") is selection, not loss.

<a id="gc-28"></a>
### GC-28 · Errors speak to the person who must act

An error says what happened, with the values involved, and what to do next when someone has to do something. It carries enough to find the cause without running the program again.

- **Why.** "Invalid input" starts an investigation. "Quantity is -3 on line 12 of orders.csv; it must be above 0" ends one.
- **Check.** Read each error message as the person who will receive it, without the code. They can tell which thing failed, with which values, and what to do. Nothing says only "something went wrong". Secrets and personal data stay out.

<a id="gc-29"></a>
### GC-29 · Release by structure

Anything acquired (a file, a lock, a connection, a transaction, a subscription, a temporary change) is released by the language's scoped construct, on every path, including the failing one. Never by remembering to call close.

- **Why.** The failing path is the one nobody tests, and the one that leaks.
- **Check.** Every acquisition sits inside a scoped construct. No acquire and release are separated by code that can fail.
- **Yields.** A resource that lives as long as the program is acquired in the heart and released when the heart shuts down.

---

## 7. Readability

> A stranger understands any file in one pass.

Code is read far more often than it is written, usually under pressure, by someone who did not write it. Every vague name, clever trick and dense line costs that reader time, every time. The plain version is the right one. The reader to write for knows the domain and the language, and has never seen this file.

Examples: [`examples/7-readability.md`](examples/7-readability.md)

<a id="gc-30"></a>
### GC-30 · The domain's words

Code uses the words the domain's own people use. One name per thing, one thing per name, in code, data, screens and documents alike.

- **Why.** When `client`, `customer` and `account` all mean the same thing, the reader has to wonder whether they do. When `user` means two things, the reader guesses wrong.
- **Check.** List the nouns in the code. No two name the same thing, and none names two things. An expert in the domain recognises their own vocabulary in the function names.

<a id="gc-31"></a>
### GC-31 · Names that tell

A name says what a thing is or does, precisely enough that the reader need not open it. A function is named for its result or its effect, a boolean for the question it answers. The wider the scope, the fuller the name. No name that says nothing (`data`, `info`, `manager`, `process`, `do`, `temp`), and no abbreviation the domain itself does not use.

- **Why.** Names are the only documentation that is read every single time.
- **Check.** Read a function with the functions it calls closed. You can tell what happens. No name needs a comment to explain it, and no function does more, or less, than its name says.
- **Yields.** Short conventional names in a small scope (`i`, `x`, `err`) are fine.

<a id="gc-32"></a>
### GC-32 · Top to bottom

A file reads like a newspaper article: what it is, then its entry points, then the pieces they use, most important first, small details last. A reader can stop as soon as they know enough.

- **Why.** A reader who has to scroll past forty helpers to find the point has learned forty things they did not need.
- **Check.** Read only the first screen of a file. You know what it is for and where to start. Callers stand above the things they call.
- **Yields.** A language that requires definition before use, or a settled convention of its community, sets the order.

<a id="gc-33"></a>
### GC-33 · Flat functions

A function deals with its special cases first and leaves early, then runs its main path without indentation. It stays at one level of detail: the steps are of the same kind, and finer detail is pushed down into named functions. More than two levels of nesting is the signal to extract. One idea per line.

- **Why.** Every level of nesting is a condition the reader has to hold in their head while reading what is inside it.
- **Check.** The main path of each function sits at the left margin. There is no `else` after a return. No line needs reading twice.
- **Yields.** Two levels is a default, not a law. A nested loop over a grid is clearer nested.

<a id="gc-34"></a>
### GC-34 · The least powerful construct

Use the plainest tool that does the job: a function before a class, plain data before an object with behaviour, composition before inheritance, a loop or a standard operation before a clever one-liner, code before code that writes code.

- **Why.** Power is the ability to surprise. The plainer the construct, the fewer things a reader has to rule out.
- **Check.** For each class, ask what state it protects: if none, it is a set of functions. For each use of inheritance, a macro or generated code, name what the plainer construct could not do.
- **Yields.** Idiom wins. What is plainest is judged in the language and the codebase at hand.

<a id="gc-35"></a>
### GC-35 · Comments say why

The code says what happens. A comment says what the code cannot: why it is done this way, what trap is here, what outside constraint applies. Hidden traps (ordering, rounding, units, a workaround) must be commented. No comment repeats the code, records its history or keeps old code alive.

- **Why.** A comment that says what the code does is a second home for the code, and drifts. A missing why is knowledge that leaves with its author.
- **Check.** Delete each comment in your head: if nothing is lost, delete it for real. Find each surprising line: a comment gives its reason. There is no commented-out code, and no comment saying what was added, fixed or changed, which is the job of version control.
- **Yields.** Documentation of a public interface describes its contract: what it does and how it fails, not how it works.

<a id="gc-36"></a>
### GC-36 · Call sites read alone

A call makes sense where it stands, without opening the definition. No bare `true`, `false` or `null` that selects a behaviour. No run of positional arguments of the same type. More than a few parameters become one named record.

- **Why.** `resize(image, 800, 600, true, false)` will be read a hundred times and understood none.
- **Check.** Read the call sites only. The meaning of each argument is clear from its name, its type or its keyword. A flag that switches a function between two behaviours is two functions.

---

## 8. Restraint

> The best code is the code that isn't there.

The chapters above say what code should be like. This one says what to leave out. Every line has to be read, understood and kept working. Authors, and AI agents more than anyone, lean towards adding: an option just in case, an abstraction for later, a second way of doing something, an old path kept to be safe. Each looks prudent on its own. Together they bury the code that matters.

Examples: [`examples/8-restraint.md`](examples/8-restraint.md)

<a id="gc-37"></a>
### GC-37 · Build what was asked

Code serves a need that exists today. No option, parameter, hook, setting or generality for a future nobody has asked for.

- **Why.** The future arrives in a different shape from the guess, and then the guess is in the way. Adding something later is cheap. Removing something others may have come to rely on is not.
- **Check.** Every parameter is given at least two different values by real callers. Every setting is set differently somewhere. Every public function has a caller. Every extension point has an extension.
- **Yields.** What is costly to change once published (a public API, a wire format, a stored schema) deserves room to grow, such as a version field. It still gets no features on speculation.

<a id="gc-38"></a>
### GC-38 · Abstraction is earned

An abstraction exists because two or more real things use it today. An interface with one implementation, a base class with one child, a factory for one product, a wrapper that only passes its arguments on: each is removed, and what it held is written inline.

- **Why.** An abstraction drawn from one example encodes that example's accidents, and every reader has to pass through the layer to find the one thing behind it.
- **Check.** For each interface, base class, generic and wrapper, count the real uses. One means inline. For each layer in a chain of calls, name what it adds. Passing things on is not an answer.
- **Yields.** A seam at a real boundary (the door of GC-09, the split of GC-11) is earned by the boundary. A stand-in written for tests does not count as a second use.

<a id="gc-39"></a>
### GC-39 · Use what is there

Before writing something new, look for what exists: a function in this codebase, this codebase's way of doing this kind of thing, the standard library, a dependency already installed, in that order. New code looks like its neighbours. A dependency is added for a real job, never for a few lines.

- **Why.** A second way of doing the same thing is a second home, and every reader then asks why there are two. Consistency lets a reader learn a codebase once.
- **Check.** Search before adding: nothing new repeats something that exists. New code cannot be told from old by its style, naming, error handling or layout. Each new dependency does something that would take real work to write and maintain.
- **Yields.** Where the existing way breaks this standard, follow it within its area and report it. Changing a convention is a change of its own, made everywhere at once (GC-40).

<a id="gc-40"></a>
### GC-40 · Finish the change

A rename, replacement or removal is finished in the same change. No old path kept beside the new one, no compatibility shim, no `_v2`, `_new`, `_old` or `legacy`, no unused code left behind, no flag that will never be turned off.

- **Why.** A half-finished change leaves two ways of doing one thing. Every later reader has to learn both, and guess which is live.
- **Check.** Search for the old name: it is gone. Search for unused functions, parameters, imports and files: there are none. Anything marked deprecated or temporary has a named user and a removal date, or does not exist.
- **Yields.** Published interfaces and stored data with users outside this codebase, and changes too large or risky to land in one piece. The old path then stays by written decision, with an owner and a removal date.
