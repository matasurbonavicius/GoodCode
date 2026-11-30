#!/usr/bin/env python3
"""Compute a league table from a team list and a match results file.

Usage: python3 table.py teams.json matches.csv

Prints a JSON array ordered by points, goal difference (both descending),
then team name. Invalid input is reported on stderr with exit status 1.
"""

import csv
import json
import re
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    """Raised for problems with the input files."""


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror or e}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")

    if not isinstance(data, list) or not all(isinstance(t, str) for t in data):
        raise InputError(f"{path}: expected a JSON array of team names")

    teams = []
    seen = set()
    for name in data:
        name = name.strip()
        if not name:
            raise InputError(f"{path}: empty team name")
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
        teams.append(name)
    return teams


def make_resolver(teams):
    """Return a function mapping a typed name to a canonical team name.

    Exact matches win; otherwise a case-insensitive match is accepted when
    it is unambiguous. Returns None for unknown names.
    """
    exact = set(teams)
    folded = {}
    for t in teams:
        folded.setdefault(t.casefold(), []).append(t)

    def resolve(name):
        name = name.strip()
        if name in exact:
            return name
        candidates = folded.get(name.casefold(), [])
        return candidates[0] if len(candidates) == 1 else None

    return resolve


def parse_int(text, minimum):
    text = text.strip()
    if not INT_RE.fullmatch(text):
        return None
    value = int(text)
    return value if value >= minimum else None


def load_matches(path, teams):
    """Parse and validate matches; return a list of (home, away, hg, ag)."""
    resolve = make_resolver(teams)
    errors = []
    matches = []
    played_in_round = set()  # (round, team)

    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror or e}")

    with f:
        try:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None or [h.strip().casefold() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}")

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                if len(row) != len(COLUMNS):
                    errors.append(f"line {line}: expected {len(COLUMNS)} columns, got {len(row)}")
                    continue

                rnd = parse_int(row[0], 1)
                home = resolve(row[1])
                away = resolve(row[2])
                hg = parse_int(row[3], 0)
                ag = parse_int(row[4], 0)

                problems = []
                if rnd is None:
                    problems.append(f"invalid round {row[0]!r}")
                if home is None:
                    problems.append(f"unknown home team {row[1]!r}")
                if away is None:
                    problems.append(f"unknown away team {row[2]!r}")
                if home is not None and home == away:
                    problems.append("home and away are the same team")
                if hg is None:
                    problems.append(f"invalid home_goals {row[3]!r}")
                if ag is None:
                    problems.append(f"invalid away_goals {row[4]!r}")
                if not problems and rnd is not None:
                    for team in (home, away):
                        if (rnd, team) in played_in_round:
                            problems.append(f"{team!r} already plays in round {rnd}")
                if problems:
                    errors.append(f"line {line}: " + "; ".join(problems))
                    continue

                played_in_round.add((rnd, home))
                played_in_round.add((rnd, away))
                matches.append((home, away, hg, ag))
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}")
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}")

    if errors:
        raise InputError("\n".join(f"{path}: {e}" for e in errors))
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for home, away, hg, ag in matches:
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
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches = load_matches(argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
