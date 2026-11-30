#!/usr/bin/env python3
"""Compute a league table from a team list (JSON) and match results (CSV).

Usage: python3 table.py teams.json matches.csv
"""

import csv
import json
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]


class InputError(Exception):
    """The input files are unusable; the message is shown to the user."""


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror or e}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")

    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    teams = []
    seen = set()
    for item in data:
        if not isinstance(item, str) or not item.strip():
            raise InputError(f"{path}: team names must be non-empty strings, got {item!r}")
        name = item.strip()
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
        teams.append(name)
    return teams


def parse_int(value, field, minimum, where):
    text = (value or "").strip()
    if not text.isascii() or not text.isdigit():
        raise InputError(f"{where}: {field} must be a whole number, got {value!r}")
    number = int(text)
    if number < minimum:
        raise InputError(f"{where}: {field} must be at least {minimum}, got {number}")
    return number


def resolve_team(value, field, teams, folded, where):
    name = (value or "").strip()
    if name in teams:
        return name
    # Volunteers may differ in capitalisation; accept if unambiguous.
    candidates = folded.get(name.casefold(), [])
    if len(candidates) == 1:
        return candidates[0]
    raise InputError(f"{where}: unknown {field} team {value!r}")


def read_matches(path, teams):
    folded = {}
    for t in teams:
        folded.setdefault(t.casefold(), []).append(t)

    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror or e}")

    matches = []
    busy = set()  # (round, team) pairs already used
    with f:
        try:
            reader = csv.reader(f)
            header = None
            for row in reader:
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                if header is None:
                    header = [c.strip().lower() for c in row]
                    if header != COLUMNS:
                        raise InputError(
                            f"{path}: header must be {','.join(COLUMNS)}, got {','.join(row)!r}"
                        )
                    continue

                where = f"{path} line {reader.line_num}"
                if len(row) != len(COLUMNS):
                    raise InputError(f"{where}: expected {len(COLUMNS)} columns, got {len(row)}")
                rnd = parse_int(row[0], "round", 1, where)
                home = resolve_team(row[1], "home", teams, folded, where)
                away = resolve_team(row[2], "away", teams, folded, where)
                if home == away:
                    raise InputError(f"{where}: a team cannot play itself ({home!r})")
                hg = parse_int(row[3], "home_goals", 0, where)
                ag = parse_int(row[4], "away_goals", 0, where)
                for team in (home, away):
                    if (rnd, team) in busy:
                        raise InputError(f"{where}: {team!r} already plays in round {rnd}")
                    busy.add((rnd, team))
                matches.append((home, away, hg, ag))
        except (csv.Error, UnicodeDecodeError) as e:
            raise InputError(f"{path}: malformed CSV: {e}")
        if header is None:
            raise InputError(f"{path}: file is empty (missing header)")
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches = read_matches(argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
