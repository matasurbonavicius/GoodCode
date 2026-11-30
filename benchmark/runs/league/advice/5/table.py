#!/usr/bin/env python3
"""Compute a league table from a team list (JSON) and match results (CSV).

Usage: python3 table.py teams.json matches.csv

Input is validated strictly: every problem found is reported on stderr (with
line numbers for the CSV) and the program exits with status 1 without printing
a table, so a typo never silently produces wrong standings.

Tolerated formatting noise: a UTF-8 BOM, surrounding whitespace, blank lines,
and team names that differ from teams.json only by letter case (when that
match is unambiguous).
"""

import csv
import json
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]


class InputError(Exception):
    """One or more problems with the input files."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror or e}"])
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError([f"{path}: invalid JSON: {e}"])

    if not isinstance(data, list):
        raise InputError([f"{path}: expected a JSON array of team names"])

    problems = []
    teams = []
    seen = set()
    for i, name in enumerate(data):
        if not isinstance(name, str) or not name.strip():
            problems.append(f"{path}: item {i} is not a non-empty string")
            continue
        name = name.strip()
        if name.casefold() in seen:
            problems.append(f"{path}: duplicate team {name!r}")
            continue
        seen.add(name.casefold())
        teams.append(name)
    if problems:
        raise InputError(problems)
    return teams


def parse_count(text, minimum):
    """Parse a whole number >= minimum from plain ASCII digits, else None."""
    text = text.strip()
    if not (text.isascii() and text.isdigit()):
        return None
    value = int(text)
    return value if value >= minimum else None


def load_matches(path, teams):
    """Return a list of (round, home, away, home_goals, away_goals)."""
    canonical = {t.casefold(): t for t in teams}
    problems = []
    matches = []
    busy = {}  # (round, team) -> line number of the match using it

    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError([f"{path}: cannot read: {e.strerror or e}"])

    with f:
        try:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None:
                raise InputError([f"{path}: file is empty (missing header)"])
            if [h.strip().casefold() for h in header] != COLUMNS:
                raise InputError(
                    [f"{path}: header must be {','.join(COLUMNS)}"]
                )

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                where = f"{path}:{line}"
                if len(row) != len(COLUMNS):
                    problems.append(
                        f"{where}: expected {len(COLUMNS)} fields, got {len(row)}"
                    )
                    continue

                rnd = parse_count(row[0], 1)
                hg = parse_count(row[3], 0)
                ag = parse_count(row[4], 0)
                home = canonical.get(row[1].strip().casefold())
                away = canonical.get(row[2].strip().casefold())

                row_problems = []
                if rnd is None:
                    row_problems.append(f"invalid round {row[0].strip()!r}")
                if home is None:
                    row_problems.append(f"unknown home team {row[1].strip()!r}")
                if away is None:
                    row_problems.append(f"unknown away team {row[2].strip()!r}")
                if home is not None and home == away:
                    row_problems.append(f"{home!r} plays itself")
                if hg is None:
                    row_problems.append(f"invalid home_goals {row[3].strip()!r}")
                if ag is None:
                    row_problems.append(f"invalid away_goals {row[4].strip()!r}")
                if rnd is not None and not row_problems:
                    for team in (home, away):
                        first = busy.get((rnd, team))
                        if first is not None:
                            row_problems.append(
                                f"{team!r} already plays in round {rnd} "
                                f"(line {first})"
                            )
                if row_problems:
                    problems.extend(f"{where}: {p}" for p in row_problems)
                    continue

                busy[(rnd, home)] = busy[(rnd, away)] = line
                matches.append((rnd, home, away, hg, ag))
        except csv.Error as e:
            raise InputError([f"{path}: malformed CSV: {e}"])
        except UnicodeDecodeError as e:
            raise InputError([f"{path}: not valid UTF-8: {e}"])

    if problems:
        raise InputError(problems)
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in teams}
    for _, home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(
        stats.values(),
        key=lambda s: (-s["points"], -s["goal_difference"], s["team"]),
    )


def main(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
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
