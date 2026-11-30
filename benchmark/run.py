"""Run the benchmark agents: every task, every arm, several times.

Usage: python3 run.py <work-directory> [runs-per-arm]

Each run is a fresh headless Claude Code session (Sonnet, --safe-mode, so no
plugins, hooks or CLAUDE.md) in its own directory under <work-directory>, which
must be outside this repository so the agent cannot find the hidden cases.
What the agent wrote is copied, unedited, to runs/<task>/<arm>/<n>/.
A run that already has a run.json is skipped, so the script can be resumed.
"""

import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BENCHMARK = Path(__file__).parent
STANDARD = BENCHMARK.parent



def rule_text(rule_id: str) -> str:
    """The rule itself, word for word from the standard, without its Why and Check."""
    standard = (STANDARD / "CODE_ARCHITECTURE.md").read_text()
    return re.search(rf"^### {rule_id} · .*\n\n(.+)$", standard, re.MULTILINE).group(1)


BASE_PROMPT = "Read TASK.md in this directory and complete the task."
ARM_PROMPTS = {
    "baseline": BASE_PROMPT,
    # "Do better": a role and adjectives, nothing that names a behaviour.
    "do-better": BASE_PROMPT
    + " You are a senior software engineer. Write clean, simple, production-quality code. No slop.",
    # One line of advice that names the behaviour this benchmark measures.
    "advice": BASE_PROMPT
    + " Write clean, production-quality code. Validate the input and handle errors properly.",
    # Two of the forty rules, pasted into the prompt: the two this benchmark measures.
    "two-rules": BASE_PROMPT
    + " Follow these two rules. " + rule_text("GC-19") + " " + rule_text("GC-24"),
    "goodcode": BASE_PROMPT
    + " Before writing any code, read goodcode/skills/goodcode/SKILL.md and follow it."
    + " The standard it refers to is goodcode/CODE_ARCHITECTURE.md.",
}
GIVEN_TO_GOODCODE = ["CODE_ARCHITECTURE.md", "skills/goodcode", "examples"]
NOT_THE_AGENTS_WORK = {"TASK.md", "goodcode", "__pycache__", ".pytest_cache", "node_modules"}
PARALLEL_RUNS = 5
RUN_TIMEOUT_SECONDS = 1200


def prepare(work_dir: Path, task: str, arm: str) -> set[str]:
    """Fill the agent's directory. Returns the names it was given."""
    shutil.rmtree(work_dir, ignore_errors=True)  # left over from a failed attempt
    work_dir.mkdir(parents=True)
    task_dir = BENCHMARK / "tasks" / task
    shutil.copy(task_dir / "TASK.md", work_dir)
    samples = list((task_dir / "sample").iterdir())
    for sample in samples:
        shutil.copy(sample, work_dir)
    if arm == "goodcode":
        for relative in GIVEN_TO_GOODCODE:
            source = STANDARD / relative
            target = work_dir / "goodcode" / relative
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, target)
    return NOT_THE_AGENTS_WORK | {sample.name for sample in samples}


class AgentRunFailed(Exception):
    pass


def run_agent(work_dir: Path, arm: str) -> dict:
    try:
        completed = subprocess.run(
            ["claude", "-p", ARM_PROMPTS[arm], "--safe-mode", "--model", "sonnet",
             "--output-format", "json", "--no-session-persistence",
             "--allowedTools", "Read,Write,Edit,Glob,Grep,Bash"],
            cwd=work_dir, capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise AgentRunFailed(f"no result after {RUN_TIMEOUT_SECONDS} seconds")
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise AgentRunFailed(f"claude printed no report: {completed.stderr.strip()[-300:]}")
    if report["is_error"]:
        raise AgentRunFailed(str(report.get("result")))
    return report


def one_run(work_root: Path, task: str, arm: str, number: int) -> str:
    kept = BENCHMARK / "runs" / task / arm / str(number)
    if (kept / "run.json").exists():
        return f"skipped {task}/{arm}/{number}"
    work_dir = work_root / task / arm / str(number)
    given = prepare(work_dir, task, arm)
    try:
        report = run_agent(work_dir, arm)
    except AgentRunFailed as failure:
        # A failed run is kept on record: dropping it would flatter the arm it belongs to.
        kept.mkdir(parents=True)
        (kept / "run.json").write_text(json.dumps(
            {"task": task, "arm": arm, "prompt": ARM_PROMPTS[arm], "failed": str(failure)}, indent=2) + "\n")
        return f"FAILED  {task}/{arm}/{number}: {failure}"
    shutil.copytree(work_dir, kept, ignore=lambda _dir, names: [n for n in names if n in given])
    (kept / "run.json").write_text(json.dumps({
        "task": task,
        "arm": arm,
        "prompt": ARM_PROMPTS[arm],
        "model": ", ".join(report["modelUsage"]),
        "cost_usd": report["total_cost_usd"],
        "duration_seconds": report["duration_ms"] / 1000,
        "output_tokens": report["usage"]["output_tokens"],
        "turns": report["num_turns"],
    }, indent=2) + "\n")
    return f"done    {task}/{arm}/{number}"


def main() -> None:
    work_root = Path(sys.argv[1]).resolve()
    runs_per_arm = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    if BENCHMARK.parent in work_root.parents or work_root == BENCHMARK.parent:
        sys.exit("error: the work directory must be outside the repository")
    tasks = sorted(p.name for p in (BENCHMARK / "tasks").iterdir() if p.is_dir())
    # Arms are interleaved so that load on the API falls on all of them alike.
    jobs = [(task, arm, n) for n in range(1, runs_per_arm + 1) for task in tasks for arm in ARM_PROMPTS]
    with ThreadPoolExecutor(PARALLEL_RUNS) as pool:
        futures = [pool.submit(one_run, work_root, *job) for job in jobs]
        for future in futures:
            print(future.result(), flush=True)


if __name__ == "__main__":
    main()
