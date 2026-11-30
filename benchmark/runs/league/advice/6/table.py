#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv.

Usage: python3 table.py teams.json matches.csv

Input is hand-typed, so it is normalised leniently (surrounding whitespace,
letter case of team names, a UTF-8 BOM, blank lines are tolerated). Anything
that cannot be interpreted unambiguously is reported with its line number and
the program exits non-zero without printing a table, rather than silently
producing wrong standings.
"""

import csv
import json
import re
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    """Raised with a list of human-readable problems."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def key(name):
    """Normalised lookup key for a team name."""
    return " ".join(name.split()).casefold()


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError([f"cannot read {path}: {e.strerror}"])
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError([f"{path}: invalid JSON: {e}"])

    if not isinstance(data, list) or not all(isinstance(t, str) for t in data):
        raise InputError([f"{path}: expected a JSON array of team names"])

    teams = {}  # normalised key -> canonical name
    problems = []
    for name in data:
        k = key(name)
        if not k:
            problems.append(f"{path}: empty team name")
        elif k in teams:
            problems.append(f"{path}: duplicate team {name!r}")
        else:
            teams[k] = name
    if problems:
        raise InputError(problems)
    return teams


def parse_int(text, minimum):
    text = text.strip()
    if not INT_RE.fullmatch(text):  # rejects signs, decimals, non-ASCII digits
        return None
    value = int(text)
    return value if value >= minimum else None


def load_matches(path, teams):
    """Return a list of (home, away, home_goals, away_goals) with canonical names."""
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError([f"cannot read {path}: {e.strerror}"])

    problems = []
    matches = []
    seen = {}  # (round, team) -> line number
    with f:
        reader = csv.reader(f)
        try:
            header = next(reader, None)
            while header is not None and not any(c.strip() for c in header):
                header = next(reader, None)  # skip leading blank lines
            if header is None:
                raise InputError([f"{path}: file is empty"])
            if [c.strip().casefold() for c in header] != COLUMNS:
                raise InputError(
                    [f"{path}: header must be {','.join(COLUMNS)}"]
                )

            for row in reader:
                line = reader.line_num
                if not any(c.strip() for c in row):
                    continue
                if len(row) != len(COLUMNS):
                    problems.append(
                        f"{path}:{line}: expected {len(COLUMNS)} fields, got {len(row)}"
                    )
                    continue

                rnd = parse_int(row[0], 1)
                hg = parse_int(row[3], 0)
                ag = parse_int(row[4], 0)
                home = teams.get(key(row[1]))
                away = teams.get(key(row[2]))

                row_problems = []
                if rnd is None:
                    row_problems.append(f"invalid round {row[0].strip()!r}")
                if home is None:
                    row_problems.append(f"unknown team {row[1].strip()!r}")
                if away is None:
                    row_problems.append(f"unknown team {row[2].strip()!r}")
                if home is not None and home == away:
                    row_problems.append(f"team {home!r} plays itself")
                if hg is None:
                    row_problems.append(f"invalid home_goals {row[3].strip()!r}")
                if ag is None:
                    row_problems.append(f"invalid away_goals {row[4].strip()!r}")
                if not row_problems and rnd is not None:
                    for team in (home, away):
                        first = seen.get((rnd, team))
                        if first is not None:
                            row_problems.append(
                                f"{team!r} already plays in round {rnd} (line {first})"
                            )
                        else:
                            seen[(rnd, team)] = line
                if row_problems:
                    problems.append(f"{path}:{line}: " + "; ".join(row_problems))
                    continue
                matches.append((home, away, hg, ag))
        except csv.Error as e:
            raise InputError([f"{path}: malformed CSV: {e}"])
        except UnicodeDecodeError as e:
            raise InputError([f"{path}: not valid UTF-8: {e}"])

    if problems:
        raise InputError(problems)
    return matches


def build_table(teams, matches):
    stats = {name: {"played": 0, "points": 0, "goal_difference": 0}
             for name in teams.values()}
    for home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    rows = [{"team": name, **s} for name, s in stats.items()]
    rows.sort(key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))
    return rows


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
