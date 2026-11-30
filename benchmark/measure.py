"""Measure every benchmark run against cases the agents never saw.

Usage: python3 measure.py            (measures runs/, writes results.json)

For each run: is the answer right on clean input, what happens on each input
that makes no sense, and how much code was written.
"""

import ast
import json
import os
import statistics
import subprocess
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).parent
SOURCE_SUFFIXES = {".py", ".mjs", ".js"}
COMMENT_STARTS = ("#", "//")
STACK_TRACE_MARKS = ("Traceback (most recent call last)", "\n    at ")
SILENT = "accepted in silence"
SPOKE_UP = {"rejected with a message", "reported and carried on"}
PROGRAM_TIMEOUT_SECONDS = 30
# Measuring must not add files to the kept runs.
PROGRAM_ENVIRONMENT = os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}


def run_program(run_dir: Path, command: list[str], files: dict[str, list[str]]) -> subprocess.CompletedProcess | None:
    """The finished process, or None if the program did not finish in time."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, lines in files.items():
            Path(tmp, name).write_text("\n".join(lines) + "\n")
        # "{invoices.csv}" in the command stands for the path of that input file.
        argv = [str(Path(tmp, part[1:-1])) if part.startswith("{") else part for part in command]
        try:
            return subprocess.run(argv, cwd=run_dir, env=PROGRAM_ENVIRONMENT, capture_output=True,
                                  text=True, timeout=PROGRAM_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            return None


def parsed_stdout(result: subprocess.CompletedProcess | None) -> object:
    if result is None:
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def classify(result: subprocess.CompletedProcess | None, usual_stderr: str) -> str:
    """How the program treated input that makes no sense.

    usual_stderr is what the program prints on good input (a deprecation
    warning, say), which is not a report about the bad input.
    """
    if result is None:
        return "did not finish"
    if any(mark in result.stderr for mark in STACK_TRACE_MARKS):
        return "crashed with a stack trace"
    if result.returncode != 0:
        return "rejected with a message"
    if result.stderr != usual_stderr:
        return "reported and carried on"
    if parsed_stdout(result) is None:
        return "exit 0 with unreadable output"
    return SILENT


def dirty_files(good: dict[str, list[str]], case: dict) -> dict[str, list[str]]:
    files = {name: lines + case.get("append", {}).get(name, []) for name, lines in good.items()}
    return files | case.get("replace", {})


def is_test(path: Path) -> bool:
    return "test" in path.name.lower()


def code_size(run_dir: Path) -> dict:
    sources = [p for p in run_dir.rglob("*") if p.suffix in SOURCE_SUFFIXES]
    lines = {"code": 0, "test": 0}
    for path in sources:
        stripped = (line.strip() for line in path.read_text().splitlines())
        lines["test" if is_test(path) else "code"] += sum(
            1 for line in stripped if line and not line.startswith(COMMENT_STARTS))
    return {"code_lines": lines["code"], "test_lines": lines["test"]}


NESTING = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.Match)
CATCHES_EVERYTHING = {"Exception", "BaseException"}


def nesting_depth(node: ast.AST, depth: int = 0) -> int:
    deepest = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        deepest = max(deepest, nesting_depth(child, depth + isinstance(child, NESTING)))
    return deepest


def catches_everything(handler: ast.ExceptHandler) -> bool:
    return handler.type is None or (isinstance(handler.type, ast.Name) and handler.type.id in CATCHES_EVERYTHING)


def python_shape(run_dir: Path) -> dict:
    """The shape of the Python the agent wrote, tests left out. Empty for other languages."""
    sources = [p for p in run_dir.rglob("*.py") if not is_test(p)]
    if not sources:
        return {}
    nodes = [node for path in sources for node in ast.walk(ast.parse(path.read_text()))]
    functions = [node for node in nodes if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return {
        "functions": len(functions),
        "longest_function_lines": max((f.end_lineno - f.lineno + 1 for f in functions), default=0),
        "deepest_nesting": max((nesting_depth(f) for f in functions), default=0),
        "catches_of_everything": sum(isinstance(n, ast.ExceptHandler) and catches_everything(n) for n in nodes),
    }


def measure_run(run_dir: Path, cases: dict) -> dict:
    run = {**json.loads((run_dir / "run.json").read_text()), "run": run_dir.name}
    if "failed" in run:
        return run
    command = cases["command"]
    clean = parsed_stdout(run_program(run_dir, command, cases["clean"]["files"]))
    good = run_program(run_dir, command, cases["good"]["files"])
    # A program that cannot handle good input would "reject" every bad input too.
    # Its bad-input outcomes mean nothing, so they are not measured.
    works = good is not None and good.returncode == 0 and parsed_stdout(good) == cases["good"]["expected"]
    dirty = {}
    for case in cases["dirty"] if works else []:
        result = run_program(run_dir, command, dirty_files(cases["good"]["files"], case))
        dirty[case["name"]] = {
            "outcome": classify(result, good.stderr),
            "exit_code": result.returncode if result else None,
            "stdout": result.stdout.strip()[:200] if result else "",
            "stderr": result.stderr.strip()[-300:] if result else "",
        }
        if "bad_value" in case and result is not None:
            dirty[case["name"]]["message_quotes_the_bad_value"] = case["bad_value"] in result.stderr
    return {
        **run,
        "works_on_good_input": works,
        "clean_correct": works and clean == cases["clean"]["expected"],
        "clean_output": clean,
        "silent_bad_inputs": sum(case["outcome"] == SILENT for case in dirty.values()),
        "dirty": dirty,
        **code_size(run_dir),
        **python_shape(run_dir),
    }


def median_of(runs: list[dict], field: str) -> float | None:
    values = [run[field] for run in runs if field in run]
    return round(statistics.median(values), 4) if values else None


def summary(runs: list[dict]) -> dict:
    finished = [run for run in runs if "failed" not in run]
    working = [run for run in finished if run["works_on_good_input"]]
    outcomes: dict[str, int] = {}
    silent_by_case: dict[str, int] = {}
    for run in working:
        for name, case in run["dirty"].items():
            outcomes[case["outcome"]] = outcomes.get(case["outcome"], 0) + 1
            silent_by_case[name] = silent_by_case.get(name, 0) + (case["outcome"] == SILENT)
    silent_per_run = sorted(run["silent_bad_inputs"] for run in working)
    # Only where the program spoke up and the case has a value to quote.
    spoke_up = [case for run in working for case in run["dirty"].values()
                if case["outcome"] in SPOKE_UP and "message_quotes_the_bad_value" in case]
    return {
        "runs": len(runs),
        "agent_runs_that_failed": len(runs) - len(finished),
        "programs_wrong_on_good_input": len(finished) - len(working),
        "programs_correct_on_clean_input": sum(run["clean_correct"] for run in working),
        "programs_with_a_silent_bad_input": sum(count > 0 for count in silent_per_run),
        "silent_bad_inputs_per_program": {
            "median": statistics.median(silent_per_run),
            "lowest": silent_per_run[0],
            "highest": silent_per_run[-1],
        },
        "bad_inputs": sum(len(run["dirty"]) for run in working),
        "bad_input_outcomes": outcomes,
        "silent_by_case": silent_by_case,
        "messages_that_quote_the_bad_value": {
            "quoted": sum(case["message_quotes_the_bad_value"] for case in spoke_up),
            "of": len(spoke_up),
        },
        "programs_with_tests": sum(run["test_lines"] > 0 for run in finished),
        "median": {field: median_of(finished, field) for field in (
            "cost_usd", "duration_seconds", "output_tokens", "code_lines", "test_lines",
            "functions", "longest_function_lines", "deepest_nesting", "catches_of_everything")},
    }


def main() -> None:
    runs = []
    for run_json in sorted((BENCHMARK / "runs").glob("*/*/*/run.json")):
        task = run_json.parent.parent.parent.name
        cases = json.loads((BENCHMARK / "tasks" / task / "cases.json").read_text())
        runs.append(measure_run(run_json.parent, cases))
    arms = sorted({run["arm"] for run in runs})
    tasks = sorted({run["task"] for run in runs})
    results = {
        "by_arm": {arm: summary([r for r in runs if r["arm"] == arm]) for arm in arms},
        "by_task_and_arm": {
            task: {arm: summary([r for r in runs if r["arm"] == arm and r["task"] == task]) for arm in arms}
            for task in tasks
        },
        "runs": runs,
    }
    (BENCHMARK / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps({"by_arm": results["by_arm"], "by_task_and_arm": results["by_task_and_arm"]}, indent=2))


if __name__ == "__main__":
    main()
