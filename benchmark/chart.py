"""Draw assets/benchmark.svg from results.json, so the picture cannot drift from the numbers.

Usage: python3 chart.py
"""

import json
from pathlib import Path

BENCHMARK = Path(__file__).parent
CHART = BENCHMARK.parent / "assets" / "benchmark.svg"

# Top to bottom. Each arm: its name in results.json, the label, and what the prompt added.
ARMS = [
    ("baseline", "Sonnet", "the task, nothing else"),
    ("do-better", "+ “do better”", "“senior engineer, clean code, no slop”"),
    ("advice", "+ one line of advice", "“validate the input, handle errors”"),
    ("two-rules", "+ 2 of GoodCode’s 40 rules", "GC-19 and GC-24 alone, in the prompt"),
    ("goodcode", "+ GoodCode", "the whole standard"),
]
BACKGROUND, PANEL, BORDER = "#0d1117", "#161b22", "#30363d"
TEXT, MUTED, GOOD, BAD, ACCENT = "#e6edf3", "#7d8590", "#7ee787", "#ff7b72", "#56d4dd"
WIDTH, TOP, ROW_HEIGHT = 880, 118, 62
DOTS_X, DOT_GAP, DOTS_PER_LINE = 300, 15, 15
COLUMNS = {"silent": 592, "longest": 716, "cost": 826}


def dots(runs: list[dict], y: float) -> str:
    """One dot per program, the ones with a silent bad input first."""
    working = sorted((run for run in runs if run.get("works_on_good_input")),
                     key=lambda run: run["silent_bad_inputs"] == 0)
    circles = []
    for index, run in enumerate(working):
        x = DOTS_X + (index % DOTS_PER_LINE) * DOT_GAP
        line_y = y - 8 + (index // DOTS_PER_LINE) * DOT_GAP
        colour = BAD if run["silent_bad_inputs"] else GOOD
        circles.append(f'<circle cx="{x}" cy="{line_y}" r="5" fill="{colour}"/>')
    return "".join(circles)


def row(index: int, arm: str, label: str, told: str, results: dict) -> str:
    y = TOP + index * ROW_HEIGHT
    summary = results["by_arm"][arm]
    runs = [run for run in results["runs"] if run["arm"] == arm]
    silent = summary["programs_with_a_silent_bad_input"]
    measured = summary["runs"] - summary["agent_runs_that_failed"] - summary["programs_wrong_on_good_input"]
    is_goodcode = arm == "goodcode"
    highlight = (f'<rect x="16.5" y="{y - 30.5}" width="{WIDTH - 33}" height="{ROW_HEIGHT - 5}" rx="8" '
                 f'fill="{GOOD}" fill-opacity=".07" stroke="{GOOD}" stroke-opacity=".5"/>') if is_goodcode else ""
    return f'''{highlight}
  <text x="32" y="{y - 4}" font-size="15" font-weight="700" fill="{GOOD if is_goodcode else TEXT}">{label}</text>
  <text x="32" y="{y + 15}" font-size="11.5" fill="{MUTED}">{told}</text>
  {dots(runs, y)}
  <text x="{COLUMNS["silent"]}" y="{y + 5}" font-size="19" font-weight="700" text-anchor="middle" fill="{BAD if silent else GOOD}">{silent} of {measured}</text>
  <text x="{COLUMNS["longest"]}" y="{y + 5}" font-size="19" font-weight="700" text-anchor="middle" fill="{TEXT}">{summary["median"]["longest_function_lines"]:g} lines</text>
  <text x="{COLUMNS["cost"]}" y="{y + 5}" font-size="19" font-weight="700" text-anchor="middle" fill="{TEXT}">${summary["median"]["cost_usd"]:.2f}</text>'''


def chart(results: dict) -> str:
    height = TOP + len(ARMS) * ROW_HEIGHT - 8
    rows = "\n".join(row(i, *arm, results) for i, arm in enumerate(ARMS))
    told = "; ".join(
        f'{label.lstrip("+ ")}: {results["by_arm"][arm]["programs_with_a_silent_bad_input"]} programs with a silent '
        f'bad input, longest function {results["by_arm"][arm]["median"]["longest_function_lines"]:g} lines, '
        f'${results["by_arm"][arm]["median"]["cost_usd"]:.2f} per program'
        for arm, label, _ in ARMS)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Benchmark results, one row per prompt. {told}.">
  <style>text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}</style>
  <rect x=".5" y=".5" width="{WIDTH - 1}" height="{height - 1}" rx="16" fill="{BACKGROUND}" stroke="{BORDER}"/>
  <text x="32" y="42" font-size="12" font-weight="600" letter-spacing="1.8" fill="{MUTED}">SAME MODEL · SAME 3 TASKS · 10 PROGRAMS PER TASK · ONLY THE PROMPT CHANGES</text>
  <g font-size="11.5" fill="{MUTED}">
    <text x="32" y="72"><tspan fill="{BAD}">●</tspan> let a nonsense input through in silence</text>
    <text x="32" y="88"><tspan fill="{GOOD}">●</tspan> did not</text>
    <text x="{DOTS_X - 5}" y="88">One dot per program</text>
    <text x="{COLUMNS["silent"]}" y="72" text-anchor="middle">Programs with a</text>
    <text x="{COLUMNS["silent"]}" y="88" text-anchor="middle">silent bad input</text>
    <text x="{COLUMNS["longest"]}" y="72" text-anchor="middle">Longest function</text>
    <text x="{COLUMNS["longest"]}" y="88" text-anchor="middle">(median, Python)</text>
    <text x="{COLUMNS["cost"]}" y="72" text-anchor="middle">Cost per</text>
    <text x="{COLUMNS["cost"]}" y="88" text-anchor="middle">program</text>
  </g>
{rows}
</svg>
'''


if __name__ == "__main__":
    CHART.write_text(chart(json.loads((BENCHMARK / "results.json").read_text())))
