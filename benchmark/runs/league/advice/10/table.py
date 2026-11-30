#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv.

Usage: python3 table.py teams.json matches.csv

Input is validated strictly: if anything is wrong, every problem found is
reported on stderr (with line numbers) and nothing is written to stdout, so a
typo can never silently produce a wrong table. Surrounding whitespace, a UTF-8
BOM and blank lines are tolerated; team names are matched case-insensitively
and reported with the spelling used in teams.json.
"""

import csv
import json
import re
import sys

EXPECTED_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
_NUMBER = re.compile(r"[0-9]+", re.ASCII)


class InputError(Exception):
    """Raised with a list of human-readable problems."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def _key(name):
    return " ".join(name.split()).casefold()


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError([f"{path}: cannot read file: {e.strerror or e}"])
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError([f"{path}: invalid JSON: {e}"])

    if not isinstance(data, list):
        raise InputError([f"{path}: expected a JSON array of team names"])

    problems = []
    teams = {}  # normalised key -> canonical name
    for i, name in enumerate(data):
        if not isinstance(name, str) or not name.strip():
            problems.append(f"{path}: entry {i} is not a non-empty string")
            continue
        canonical = " ".join(name.split())
        key = _key(canonical)
        if key in teams:
            problems.append(f"{path}: duplicate team {canonical!r}")
            continue
        teams[key] = canonical
    if problems:
        raise InputError(problems)
    return teams


def _parse_number(text, minimum):
    text = text.strip()
    if not _NUMBER.fullmatch(text):
        return None
    value = int(text)
    return value if value >= minimum else None


def load_matches(path, teams):
    """Return a list of (round, home, away, home_goals, away_goals)."""
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError([f"{path}: cannot read file: {e.strerror or e}"])

    problems = []
    matches = []
    seen = {}  # (round, team) -> line number of the match it played in
    with f:
        reader = csv.reader(f, skipinitialspace=True)
        try:
            header = None
            for row in reader:
                if any(cell.strip() for cell in row):
                    header = [cell.strip().casefold() for cell in row]
                    break
            if header != EXPECTED_COLUMNS:
                raise InputError(
                    [f"{path}: header must be {','.join(EXPECTED_COLUMNS)}"]
                )

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                where = f"{path}:{line}"
                if len(row) != len(EXPECTED_COLUMNS):
                    problems.append(
                        f"{where}: expected {len(EXPECTED_COLUMNS)} columns, "
                        f"got {len(row)}"
                    )
                    continue

                rnd = _parse_number(row[0], 1)
                hg = _parse_number(row[3], 0)
                ag = _parse_number(row[4], 0)
                home = teams.get(_key(row[1]))
                away = teams.get(_key(row[2]))

                row_problems = []
                if rnd is None:
                    row_problems.append(f"invalid round {row[0]!r}")
                if home is None:
                    row_problems.append(f"unknown home team {row[1]!r}")
                if away is None:
                    row_problems.append(f"unknown away team {row[2]!r}")
                if home is not None and home == away:
                    row_problems.append(f"{home!r} plays itself")
                if hg is None:
                    row_problems.append(f"invalid home_goals {row[3]!r}")
                if ag is None:
                    row_problems.append(f"invalid away_goals {row[4]!r}")
                if rnd is not None:
                    for team in {home, away} - {None}:
                        first = seen.get((rnd, team))
                        if first is not None:
                            row_problems.append(
                                f"{team!r} already plays in round {rnd} "
                                f"(line {first})"
                            )
                        else:
                            seen[(rnd, team)] = line

                if row_problems:
                    problems.append(f"{where}: " + "; ".join(row_problems))
                else:
                    matches.append((rnd, home, away, hg, ag))
        except csv.Error as e:
            raise InputError(problems + [f"{path}: malformed CSV: {e}"])

    if problems:
        raise InputError(problems)
    return matches


def build_table(teams, matches):
    stats = {
        name: {"team": name, "played": 0, "points": 0, "goal_difference": 0}
        for name in teams.values()
    }
    for _rnd, home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            row = stats[team]
            row["played"] += 1
            row["goal_difference"] += scored - conceded
            row["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(
        stats.values(),
        key=lambda r: (-r["points"], -r["goal_difference"], r["team"]),
    )


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches = load_matches(argv[2], teams)
    except InputError as e:
        for problem in e.problems:
            print(f"error: {problem}", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
