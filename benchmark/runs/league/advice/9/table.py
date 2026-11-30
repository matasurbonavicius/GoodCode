#!/usr/bin/env python3
"""Compute a league table from a team list and a match results file.

Usage: python3 table.py teams.json matches.csv

Input is hand-typed, so harmless noise is tolerated (BOM, surrounding
whitespace, blank lines, differences in letter case in team names). Anything
that would make the table wrong (unknown teams, bad numbers, a team playing
twice in a round, ...) is reported with its line number and the program exits
with status 1 without printing a table.
"""

import csv
import json
import re
import sys

EXPECTED_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
_INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    """The input files are unusable; carries one or more messages."""

    def __init__(self, messages):
        super().__init__("\n".join(messages))
        self.messages = list(messages)


def _key(name):
    return " ".join(name.split()).casefold()


def load_teams(path):
    """Return the team names, in file order."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError([f"{path}: cannot read file: {e.strerror or e}"])
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError([f"{path}: invalid JSON: {e}"])

    if not isinstance(data, list):
        raise InputError([f"{path}: expected a JSON array of team names"])

    teams = []
    seen = {}
    errors = []
    for i, name in enumerate(data):
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{path}: entry {i}: expected a non-empty string")
            continue
        name = name.strip()
        k = _key(name)
        if k in seen:
            errors.append(f"{path}: entry {i}: duplicate team {name!r} "
                          f"(same as {seen[k]!r})")
            continue
        seen[k] = name
        teams.append(name)
    if errors:
        raise InputError(errors)
    return teams


def _parse_int(text, field, minimum):
    text = text.strip()
    if not _INT_RE.fullmatch(text):
        raise ValueError(f"{field} must be a whole number, got {text!r}")
    value = int(text)
    if value < minimum:
        raise ValueError(f"{field} must be at least {minimum}, got {value}")
    return value


def compute_table(teams, matches_path):
    """Return a list of per-team stat dicts, sorted for output."""
    by_key = {_key(t): t for t in teams}
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in teams}
    busy = set()  # (round, team) pairs already used
    errors = []

    try:
        f = open(matches_path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError([f"{matches_path}: cannot read file: "
                          f"{e.strerror or e}"])

    with f:
        reader = csv.reader(f, skipinitialspace=True)
        try:
            header = None
            for row in reader:
                if any(cell.strip() for cell in row):
                    header = [c.strip().casefold() for c in row]
                    break
            if header != EXPECTED_COLUMNS:
                raise InputError([
                    f"{matches_path}: line {reader.line_num}: header must be "
                    f"{','.join(EXPECTED_COLUMNS)}"])

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                try:
                    _apply_row(row, by_key, stats, busy)
                except ValueError as e:
                    errors.append(f"{matches_path}: line {line}: {e}")
        except csv.Error as e:
            raise InputError([f"{matches_path}: line {reader.line_num}: "
                              f"malformed CSV: {e}"])
        except UnicodeDecodeError as e:
            raise InputError([f"{matches_path}: not valid UTF-8: {e}"])

    if errors:
        raise InputError(errors)

    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"],
                                 s["team"]))


def _apply_row(row, by_key, stats, busy):
    if len(row) != len(EXPECTED_COLUMNS):
        raise ValueError(f"expected {len(EXPECTED_COLUMNS)} columns, "
                         f"got {len(row)}")
    rnd_s, home_s, away_s, hg_s, ag_s = row

    problems = []

    def attempt(fn, *args):
        try:
            return fn(*args)
        except ValueError as e:
            problems.append(str(e))

    rnd = attempt(_parse_int, rnd_s, "round", 1)
    hg = attempt(_parse_int, hg_s, "home_goals", 0)
    ag = attempt(_parse_int, ag_s, "away_goals", 0)

    teams = []
    for field, text in (("home", home_s), ("away", away_s)):
        team = by_key.get(_key(text))
        if team is None:
            problems.append(f"{field} team {text.strip()!r} is not in the "
                            f"team list")
        teams.append(team)
    home, away = teams
    if home is not None and home == away:
        problems.append(f"{home!r} cannot play against itself")

    if rnd is not None:
        for team in {home, away} - {None}:
            if (rnd, team) in busy:
                problems.append(f"{team!r} already has a match in round {rnd}")

    if problems:
        raise ValueError("; ".join(problems))

    busy.add((rnd, home))
    busy.add((rnd, away))
    diff = hg - ag
    for team, gd, pts in ((home, diff, _points(hg, ag)),
                          (away, -diff, _points(ag, hg))):
        s = stats[team]
        s["played"] += 1
        s["points"] += pts
        s["goal_difference"] += gd


def _points(scored, conceded):
    if scored > conceded:
        return 3
    return 1 if scored == conceded else 0


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        table = compute_table(teams, argv[2])
    except InputError as e:
        for message in e.messages:
            print(f"error: {message}", file=sys.stderr)
        return 1
    print(json.dumps(table))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
