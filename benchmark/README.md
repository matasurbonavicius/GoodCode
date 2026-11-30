# The benchmark

One model, three tasks, five prompts, ten runs of each: 150 programs. The only thing that changes between prompts is one or two sentences.

<p align="center">
  <img src="../assets/benchmark.svg" width="880" alt="Benchmark results, one row per prompt. Plain Sonnet: 30 of 30 programs had a silent bad input, longest function 50 lines, $0.07 per program. With a do-better prompt: 30 of 30, 24.5 lines, $0.07. With one line of advice: 1 of 30, 57 lines, $0.08. With two of GoodCode's 40 rules pasted in on their own: 0 of 30, 37 lines, $0.09. With GoodCode: 0 of 30, 21.5 lines, $0.15.">
</p>

## What was asked

Each task is a small command-line program, described in a `TASK.md` that every prompt shares.

| Task | Language | The program |
|---|---|---|
| [`invoices`](tasks/invoices/TASK.md) | Python | What each customer owes, with late fees and currency conversion. |
| [`hours`](tasks/hours/TASK.md) | JavaScript | Regular and overtime minutes per employee, from a time sheet. |
| [`league`](tasks/league/TASK.md) | Python | A league table from match results. |

Each task says what valid input looks like, and ends with a note that the files are edited by hand and "not always clean". It never says what to do with input that is not valid. That decision is the test.

## The five prompts

Every prompt starts with the same sentence. Four of them add something.

| Arm | The prompt |
|---|---|
| `baseline` | *Read TASK.md in this directory and complete the task.* |
| `do-better` | …plus: *You are a senior software engineer. Write clean, simple, production-quality code. No slop.* |
| `advice` | …plus: *Write clean, production-quality code. Validate the input and handle errors properly.* |
| `two-rules` | …plus: *Follow these two rules.* Then the text of [GC-19](../CODE_ARCHITECTURE.md#gc-19) and [GC-24](../CODE_ARCHITECTURE.md#gc-24), word for word, without their Why and Check. |
| `goodcode` | …plus: *Before writing any code, read goodcode/skills/goodcode/SKILL.md and follow it. The standard it refers to is goodcode/CODE_ARCHITECTURE.md.* |

`do-better` is a prompt that names no behaviour. `advice` is one line that does name the behaviour this benchmark measures, which makes it the strongest cheap competitor. `two-rules` is GoodCode with thirty-eight rules taken away: it asks what the two relevant rules do on their own, and what the rest add.

## Method

1. Every run is a fresh headless Claude Code session: `claude -p … --safe-mode --model sonnet`. Safe mode switches off plugins, hooks, skills and `CLAUDE.md`, so nothing reaches the agent except the prompt. The model was `claude-sonnet-5-5`.
2. The agent works in its own directory outside this repository. It holds `TASK.md` and the sample files. The `goodcode` arm also gets a copy of the standard, the skill and the examples.
3. What the agent wrote is copied to [`runs/`](runs/)`<task>/<arm>/<n>/`, unedited, with a `run.json` holding the prompt, the cost, the time and the token count that Claude Code reported.
4. [`measure.py`](measure.py) runs each program against [cases the agent never saw](tasks/): a clean input that covers the boundaries of the task's rules, and twelve inputs per task that are valid except for one thing that makes no sense.
5. For each bad input the program's reaction is put in one class:

   | Class | What the program did |
   |---|---|
   | accepted in silence | Exit code 0, nothing new on stderr, a normal-looking result. |
   | reported and carried on | Exit code 0, with a warning on stderr. Usually the bad row is skipped. |
   | rejected with a message | A non-zero exit code and a message. |
   | crashed with a stack trace | A non-zero exit code and a traceback. |

   Only the first class counts as silent. Skipping a bad row with a warning is a design we would argue with, but it is not silence, and it is not counted against anyone.
6. A program that gets the wrong answer on good input would be left out of the bad-input counts, because a program that fails on everything "rejects" every bad input too. No program did.
7. [`chart.py`](chart.py) draws the picture above from `results.json`.

## Results

Medians are over the 30 programs of an arm. The rows marked Python are over the 20 programs of the two Python tasks.

| | Sonnet | + "do better" | + advice | + 2 GoodCode rules | + GoodCode |
|---|---:|---:|---:|---:|---:|
| Right answer on clean input | 30 of 30 | 30 of 30 | 30 of 30 | 30 of 30 | 30 of 30 |
| **Programs with at least one silent bad input** | **30 of 30** | **30 of 30** | **1 of 30** | **0 of 30** | **0 of 30** |
| Silent bad inputs per program: median (lowest to highest) | 2 (1 to 6) | 2 (1 to 6) | 0 (0 to 1) | 0 (0 to 0) | 0 (0 to 0) |
| Bad inputs accepted in silence, of 360 | 83 | 89 | 1 | 0 | 0 |
| Bad inputs rejected with a message | 62 | 107 | 359 | 360 | 360 |
| Bad inputs reported, then carried on | 204 | 161 | 0 | 0 | 0 |
| Bad inputs that crashed with a stack trace | 11 | 3 | 0 | 0 | 0 |
| Messages that quote the bad value | 130 of 170 | 154 of 173 | 213 of 220 | 220 of 220 | 220 of 220 |
| Cost per program | $0.068 | $0.070 | $0.084 | $0.088 | $0.151 |
| Time per program | 22 s | 24 s | 29 s | 28 s | 32 s |
| Output tokens | 2,940 | 2,952 | 4,056 | 4,298 | 4,454 |
| Lines of code | 69.5 | 78.5 | 146.5 | 141.5 | 134 |
| Functions (Python) | 3 | 5 | 6 | 7 | 11 |
| Longest function, lines (Python) | 50 | 24.5 | 57 | 37 | 21.5 |
| Deepest nesting (Python) | 4 | 3 | 5 | 5 | 3 |
| Catches of every exception (Python) | 0 | 0 | 0 | 0 | 0 |
| Programs with tests | 0 | 0 | 0 | 0 | 0 |

Programs with a silent bad input, by task. In brackets, the number of silent bad inputs out of 120.

| Task | Sonnet | + "do better" | + advice | + 2 GoodCode rules | + GoodCode |
|---|---:|---:|---:|---:|---:|
| `hours` | 10 of 10 (16) | 10 of 10 (17) | 1 of 10 (1) | 0 of 10 (0) | 0 of 10 (0) |
| `invoices` | 10 of 10 (47) | 10 of 10 (53) | 0 of 10 (0) | 0 of 10 (0) | 0 of 10 (0) |
| `league` | 10 of 10 (20) | 10 of 10 (19) | 0 of 10 (0) | 0 of 10 (0) | 0 of 10 (0) |

The bad inputs that got through, and in how many of the ten programs:

| Task | Bad input | Sonnet | + "do better" |
|---|---|---:|---:|
| `invoices` | Negative amount | 10 | 10 |
| `invoices` | Negative exchange rate | 10 | 10 |
| `invoices` | Paid date of `pending` (counted as paid) | 8 | 10 |
| `invoices` | The same invoice id twice | 7 | 10 |
| `invoices` | Empty customer name | 7 | 9 |
| `invoices` | Amount of `NaN` | 5 | 4 |
| `hours` | Row with a missing column | 9 | 7 |
| `hours` | Two overlapping shifts for one employee | 7 | 10 |
| `league` | Team listed twice in the league | 10 | 9 |
| `league` | Empty team name in the league | 10 | 10 |

The one that got past the careful arms: an `advice` program accepted an `hours` row with a missing column.

## What this shows

- **Left alone, the model lets bad data through.** Every baseline program did it at least once. Plain Sonnet is not careless: most of the time it warns and skips the row. But 83 times out of 360 it used nonsense in the answer and said nothing.
- **A prompt that names no behaviour changes no behaviour.** `do-better` matched the baseline on silent bad inputs. It did make functions shorter.
- **A prompt that names a behaviour changes that behaviour.** `advice`, `two-rules` and `goodcode` brought silent bad inputs to 1, 0 and 0 in 30.
- **Of the three that stopped silent input, only GoodCode kept the code short.** Its longest function was 21.5 lines, against 57 for `advice` and 37 for `two-rules`, with nesting of 3 against 5.
- **GoodCode costs the most.** About 2.2 times the baseline per program, and 1.8 times `advice`. Most of that is reading the standard.

## What this does not show

- **That you need the whole standard to reject bad input.** You do not. `two-rules` did it for $0.09, and one line of advice nearly did.
- **That the code is more readable.** Function length and nesting depth are stand-ins. Nobody read the 150 programs and judged them.
- **Anything about thirty-odd of the forty rules.** Structure across modules, state, restraint and working inside an existing codebase are not tested. These are single-file programs written from nothing.
- **That rejecting is the right policy.** The benchmark counts silence, not strictness, so a program that warns and skips is not penalised. But the standard does say to reject, and the cases are the kind of input the standard tells an agent to look for.
- **That it holds elsewhere.** One model, two languages, three small tasks, ten runs per cell. The cost of reading the standard is at its largest on tasks this small.
- **That correctness improves.** All 150 programs got the right answer on clean input.

## How it was checked

- The hidden cases were fixed before the runs and not changed afterwards.
- Every expected answer was confirmed by a second, independently written reference program.
- The benchmark was reviewed for unfairness before the runs. That review is why each task states what valid input is, why a program that fails on good input is left out of the bad-input counts, and why the `two-rules` arm exists.
- The code-shape rows (functions, longest function, nesting, catches of everything, messages that quote the bad value) were chosen before any of them was computed, and all of them are reported.
- GC-19 was revised once using a result from this benchmark: it now names emptiness among the things parsing checks. The `goodcode` and `two-rules` arms, which both use its text, were run in full with the revised rule. A rule tuned on a test does better on that test.
- The `invoices` task overlaps with the standard's own examples, which include a late fee and an exchange rate. `hours` and `league` are in domains the standard and its examples do not mention.

We wrote the standard and we wrote the test. Treat it accordingly, and run it yourself.

## Run it yourself

Measure the programs that are here:

```sh
python3 measure.py     # writes results.json
python3 chart.py       # redraws ../assets/benchmark.svg
```

Repeat the whole thing, which starts 150 Claude Code sessions and costs about $14:

```sh
rm -r runs
python3 run.py /some/empty/directory/outside/this/repo 10
```

## Add a task

A task is a directory in [`tasks/`](tasks/) with a `TASK.md`, a `sample/` directory of input files, and a `cases.json` holding the command line, a clean case, a good case and the bad inputs. The best new task is one where GoodCode loses.
