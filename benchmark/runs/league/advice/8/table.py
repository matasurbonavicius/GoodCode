#!/usr/bin/env python3
"""Compute a league table from a team list (JSON) and match results (CSV).

Usage: python3 table.py teams.json matches.csv

Prints a JSON array of {team, played, points, goal_difference}, ordered by
points desc, goal difference desc, team name. Input is validated strictly:
if any problem is found, all problems are reported on stderr, nothing is
printed on stdout, and the exit status is 1 (2 for usage errors).

Tolerated formatting noise: UTF-8 BOM, surrounding whitespace, blank lines,
header/team-name case differences (team names are matched case-insensitively
and reported as spelled in teams.json).
"""

import csv
import json
import re
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    """Raised for unreadable or structurally invalid input files."""


def _key(name):
    return " ".join(name.split()).casefold()


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror or e}")
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")

    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")

    teams = {}  # normalised key -> canonical name
    errors = []
    for i, name in enumerate(data):
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{path}: item {i}: team name must be a non-empty string")
            continue
        canonical = " ".join(name.split())
        k = _key(name)
        if k in teams:
            errors.append(f"{path}: item {i}: duplicate team {canonical!r}")
            continue
        teams[k] = canonical
    if errors:
        raise InputError("\n".join(errors))
    return teams


def _parse_int(text, minimum):
    text = text.strip()
    if not INT_RE.fullmatch(text):
        return None
    value = int(text)
    return value if value >= minimum else None


def load_matches(path, teams):
    """Return (matches, errors); matches are (home, away, hg, ag) tuples."""
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror or e}")

    matches, errors = [], []
    seen = set()  # (round, team) pairs, to enforce one match per round
    with f:
        try:
            reader = csv.reader(f, skipinitialspace=True)
            header = next(reader, None)
            while header is not None and not any(c.strip() for c in header):
                header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty")
            if [c.strip().casefold() for c in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}")

            for row in reader:
                line = reader.line_num
                if not any(c.strip() for c in row):
                    continue
                if len(row) != len(COLUMNS):
                    errors.append(f"{path}:{line}: expected {len(COLUMNS)} fields, got {len(row)}")
                    continue
                rnd_s, home_s, away_s, hg_s, ag_s = row
                problems = []

                rnd = _parse_int(rnd_s, 1)
                if rnd is None:
                    problems.append(f"invalid round {rnd_s.strip()!r}")
                hg = _parse_int(hg_s, 0)
                if hg is None:
                    problems.append(f"invalid home_goals {hg_s.strip()!r}")
                ag = _parse_int(ag_s, 0)
                if ag is None:
                    problems.append(f"invalid away_goals {ag_s.strip()!r}")

                home = teams.get(_key(home_s))
                away = teams.get(_key(away_s))
                if home is None:
                    problems.append(f"unknown home team {home_s.strip()!r}")
                if away is None:
                    problems.append(f"unknown away team {away_s.strip()!r}")
                if home is not None and home == away:
                    problems.append(f"team {home!r} plays itself")

                if not problems and rnd is not None:
                    for team in (home, away):
                        if (rnd, team) in seen:
                            problems.append(f"team {team!r} already has a match in round {rnd}")
                    seen.update(((rnd, home), (rnd, away)))

                if problems:
                    errors.append(f"{path}:{line}: " + "; ".join(problems))
                else:
                    matches.append((home, away, hg, ag))
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}")
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}")
    return matches, errors


def build_table(teams, matches):
    stats = {name: {"team": name, "played": 0, "points": 0, "goal_difference": 0}
             for name in teams.values()}
    for home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches, errors = load_matches(argv[2], teams)
    except InputError as e:
        print(e, file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
