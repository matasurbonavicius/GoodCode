#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv.

Usage: python3 table.py teams.json matches.csv

Input problems are reported on stderr (with line numbers) and the program
exits with status 1 without printing a table, so a typo can never silently
produce a wrong standing.
"""

import csv
import json
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]


class InputError(Exception):
    pass


def norm(name):
    """Key used to match team names: ignores surrounding space and case."""
    return " ".join(name.split()).casefold()


def load_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"{path}: {e.strerror or e}")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")

    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")

    teams = {}  # normalised key -> official name
    for item in data:
        if not isinstance(item, str) or not norm(item):
            raise InputError(f"{path}: team names must be non-empty strings, got {item!r}")
        key = norm(item)
        if key in teams:
            raise InputError(f"{path}: duplicate team {item!r}")
        teams[key] = item.strip()
    return teams


def parse_count(text, minimum):
    """Parse a whole number >= minimum; return None if invalid."""
    text = text.strip()
    if not text.isascii() or not text.isdigit():
        return None
    value = int(text)
    return value if value >= minimum else None


def read_matches(path, teams):
    """Return (matches, errors); matches are (home, away, hg, ag) tuples."""
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"{path}: {e.strerror or e}")

    matches, errors = [], []
    seen = {}  # (round, team) -> line number
    with f:
        try:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None or [h.strip().casefold() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be: {','.join(COLUMNS)}")

            for row in reader:
                line = reader.line_num
                if not any(cell.strip() for cell in row):
                    continue  # blank line
                if len(row) != len(COLUMNS):
                    errors.append(f"{path}:{line}: expected {len(COLUMNS)} columns, got {len(row)}")
                    continue

                problems = []
                rnd = parse_count(row[0], 1)
                if rnd is None:
                    problems.append(f"invalid round {row[0]!r}")
                hg = parse_count(row[3], 0)
                if hg is None:
                    problems.append(f"invalid home_goals {row[3]!r}")
                ag = parse_count(row[4], 0)
                if ag is None:
                    problems.append(f"invalid away_goals {row[4]!r}")

                sides = []
                for label, cell in (("home", row[1]), ("away", row[2])):
                    team = teams.get(norm(cell))
                    if team is None:
                        problems.append(f"unknown {label} team {cell!r}")
                    sides.append(team)
                home, away = sides
                if home is not None and home == away:
                    problems.append(f"{home!r} cannot play itself")

                if not problems and rnd is not None:
                    for team in (home, away):
                        if (rnd, team) in seen:
                            problems.append(
                                f"{team!r} already plays in round {rnd} (line {seen[(rnd, team)]})"
                            )
                if problems:
                    errors.append(f"{path}:{line}: " + "; ".join(problems))
                    continue

                seen[(rnd, home)] = seen[(rnd, away)] = line
                matches.append((home, away, hg, ag))
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV: {e}")
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}")
    return matches, errors


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in teams.values()}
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
        matches, errors = read_matches(argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        print(f"{len(errors)} invalid row(s); no table produced", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
