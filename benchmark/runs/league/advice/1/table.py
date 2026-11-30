#!/usr/bin/env python3
"""Compute a league table from a team list (JSON) and match results (CSV).

Usage: python3 table.py teams.json matches.csv
"""
import csv
import json
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]


class InputError(Exception):
    """Raised when an input file is malformed."""


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    teams = []
    for item in data:
        if not isinstance(item, str) or not item.strip():
            raise InputError(f"{path}: team names must be non-empty strings, got {item!r}")
        name = item.strip()
        if name in teams:
            raise InputError(f"{path}: duplicate team {name!r}")
        teams.append(name)
    return teams


def parse_count(value, field, minimum, where):
    value = (value or "").strip()
    if not (value.isascii() and value.isdigit()):
        raise InputError(f"{where}: {field} must be a whole number, got {value!r}")
    number = int(value)
    if number < minimum:
        raise InputError(f"{where}: {field} must be at least {minimum}, got {number}")
    return number


def load_matches(path, teams):
    known = set(teams)
    matches = []
    seen = set()  # (round, team) pairs, a team plays once per round
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = None
            for row in reader:
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                if header is None:
                    header = [c.strip().lower() for c in row]
                    if header != COLUMNS:
                        raise InputError(
                            f"{path}: header must be {','.join(COLUMNS)}, got {','.join(row)}"
                        )
                    continue
                where = f"{path} line {reader.line_num}"
                if len(row) != len(COLUMNS):
                    raise InputError(f"{where}: expected {len(COLUMNS)} columns, got {len(row)}")
                rnd = parse_count(row[0], "round", 1, where)
                home, away = row[1].strip(), row[2].strip()
                for role, name in (("home", home), ("away", away)):
                    if name not in known:
                        raise InputError(f"{where}: unknown {role} team {name!r}")
                if home == away:
                    raise InputError(f"{where}: team {home!r} cannot play itself")
                hg = parse_count(row[3], "home_goals", 0, where)
                ag = parse_count(row[4], "away_goals", 0, where)
                for name in (home, away):
                    if (rnd, name) in seen:
                        raise InputError(f"{where}: {name!r} already plays in round {rnd}")
                    seen.add((rnd, name))
                matches.append((home, away, hg, ag))
            if header is None:
                raise InputError(f"{path}: file is empty (missing header)")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}")
    except (csv.Error, UnicodeDecodeError) as e:
        raise InputError(f"{path}: {e}")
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
