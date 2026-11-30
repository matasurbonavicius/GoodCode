#!/usr/bin/env python3
"""Compute a league table from a team list (JSON) and match results (CSV).

Usage: python3 table.py teams.json matches.csv

Prints one JSON array on stdout. If the input is invalid, nothing is printed
on stdout; every problem found is reported on stderr and the exit status is 1.
"""

import csv
import json
import re
import sys

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
WIN_POINTS = 3
DRAW_POINTS = 1
_INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    """Raised for unusable input; carries a list of messages."""

    def __init__(self, messages):
        super().__init__("\n".join(messages))
        self.messages = messages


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

    errors = []
    teams = []
    seen = set()
    for i, name in enumerate(data):
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{path}: entry {i}: team name must be a non-empty string")
            continue
        name = name.strip()
        if name in seen:
            errors.append(f"{path}: duplicate team {name!r}")
            continue
        seen.add(name)
        teams.append(name)
    if errors:
        raise InputError(errors)
    return teams


def parse_count(value, minimum):
    """Parse a whole number >= minimum, or return None."""
    value = value.strip()
    if not _INT_RE.fullmatch(value):
        return None
    number = int(value)
    return number if number >= minimum else None


def load_matches(path, teams):
    """Return a list of (home, away, home_goals, away_goals)."""
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError([f"{path}: cannot read file: {e.strerror or e}"])

    errors = []
    matches = []
    known = set(teams)
    played_in_round = set()  # (round, team)

    with f:
        try:
            reader = csv.reader(f, skipinitialspace=True)
            header = next(reader, None)
            if header is None:
                raise InputError([f"{path}: file is empty (missing header)"])
            header = [h.strip().lower() for h in header]
            if header != COLUMNS:
                raise InputError(
                    [f"{path}: header must be {','.join(COLUMNS)}; got {','.join(header)}"]
                )

            for row in reader:
                line = reader.line_num
                if not row or all(not cell.strip() for cell in row):
                    continue  # blank line
                where = f"{path}: line {line}"
                if len(row) != len(COLUMNS):
                    errors.append(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
                    continue

                rnd = parse_count(row[0], 1)
                home, away = row[1].strip(), row[2].strip()
                home_goals = parse_count(row[3], 0)
                away_goals = parse_count(row[4], 0)

                problems = []
                if rnd is None:
                    problems.append(f"round {row[0].strip()!r} is not a whole number >= 1")
                for label, team in (("home", home), ("away", away)):
                    if team not in known:
                        problems.append(f"{label} team {team!r} is not in the team list")
                if home and home == away:
                    problems.append(f"team {home!r} plays itself")
                if home_goals is None:
                    problems.append(f"home_goals {row[3].strip()!r} is not a whole number >= 0")
                if away_goals is None:
                    problems.append(f"away_goals {row[4].strip()!r} is not a whole number >= 0")
                if problems:
                    errors.append(f"{where}: " + "; ".join(problems))
                    continue

                for team in (home, away):
                    if (rnd, team) in played_in_round:
                        problems.append(f"team {team!r} already has a match in round {rnd}")
                if problems:
                    errors.append(f"{where}: " + "; ".join(problems))
                    continue
                played_in_round.update([(rnd, home), (rnd, away)])
                matches.append((home, away, home_goals, away_goals))
        except csv.Error as e:
            raise InputError([f"{path}: malformed CSV: {e}"])
        except UnicodeDecodeError as e:
            raise InputError([f"{path}: not valid UTF-8: {e}"])

    if errors:
        raise InputError(errors)
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            row = stats[team]
            row["played"] += 1
            row["goal_difference"] += scored - conceded
            if scored > conceded:
                row["points"] += WIN_POINTS
            elif scored == conceded:
                row["points"] += DRAW_POINTS
    return sorted(
        stats.values(),
        key=lambda r: (-r["points"], -r["goal_difference"], r["team"]),
    )


def main(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches = load_matches(argv[2], teams)
    except InputError as e:
        for message in e.messages:
            print(message, file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
