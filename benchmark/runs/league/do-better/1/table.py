#!/usr/bin/env python3
"""Compute a league table from a team list and a match results file.

Usage: python3 table.py teams.json matches.csv

The results are hand-typed, so input is read leniently: surrounding whitespace,
a UTF-8 BOM, blank lines and differences in team-name case are tolerated.
Rows that cannot be trusted (bad numbers, unknown teams, a team playing twice
in one round, ...) are skipped and reported on stderr; the table is still
printed from the remaining rows.
"""

import csv
import json
import sys

COLUMNS = ("round", "home", "away", "home_goals", "away_goals")


def parse_count(text, minimum):
    """Parse a whole number >= minimum; accept "3" and "3.0" but not "3.5"."""
    text = text.strip()
    try:
        value = int(text)
    except ValueError:
        number = float(text)  # ValueError propagates for non-numeric text
        if not number.is_integer():
            raise ValueError(f"not a whole number: {text!r}")
        value = int(number)
    if value < minimum:
        raise ValueError(f"must be at least {minimum}: {text!r}")
    return value


def parse_match(row, teams_by_key):
    """Return (round, home, away, home_goals, away_goals) or raise ValueError."""
    if any(row.get(column) is None for column in COLUMNS):
        raise ValueError("missing column")
    names = []
    for column in ("home", "away"):
        key = row[column].strip().casefold()
        if key not in teams_by_key:
            raise ValueError(f"unknown team: {row[column].strip()!r}")
        names.append(teams_by_key[key])
    home, away = names
    if home == away:
        raise ValueError("team plays itself")
    return (
        parse_count(row["round"], 1),
        home,
        away,
        parse_count(row["home_goals"], 0),
        parse_count(row["away_goals"], 0),
    )


def read_matches(path, teams_by_key):
    """Yield (line_number, match_or_None, error_or_None) for each data row."""
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        reader.fieldnames = [name.strip().casefold() for name in reader.fieldnames or []]
        missing = [column for column in COLUMNS if column not in reader.fieldnames]
        if missing:
            raise SystemExit(f"{path}: missing columns: {', '.join(missing)}")
        for row in reader:
            if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
                continue  # blank line
            try:
                yield reader.line_num, parse_match(row, teams_by_key), None
            except ValueError as error:
                yield reader.line_num, None, str(error)


def build_table(teams, matches):
    stats = {team: {"team": team, "played": 0, "points": 0, "goal_difference": 0} for team in teams}
    for _, home, away, home_goals, away_goals in matches:
        for team, scored, conceded in ((home, home_goals, away_goals), (away, away_goals, home_goals)):
            entry = stats[team]
            entry["played"] += 1
            entry["goal_difference"] += scored - conceded
            entry["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(), key=lambda e: (-e["points"], -e["goal_difference"], e["team"]))


def main(argv):
    if len(argv) != 3:
        raise SystemExit("usage: table.py teams.json matches.csv")
    teams_path, matches_path = argv[1:]

    with open(teams_path, encoding="utf-8-sig") as file:
        teams = json.load(file)
    teams_by_key = {team.strip().casefold(): team for team in teams}

    accepted = []
    busy = set()  # (round, team) pairs already used
    for line, match, error in read_matches(matches_path, teams_by_key):
        if match is None:
            print(f"{matches_path}:{line}: skipped, {error}", file=sys.stderr)
            continue
        round_number, home, away = match[:3]
        if (round_number, home) in busy or (round_number, away) in busy:
            print(f"{matches_path}:{line}: skipped, team already played in round {round_number}", file=sys.stderr)
            continue
        busy.update(((round_number, home), (round_number, away)))
        accepted.append(match)

    print(json.dumps(build_table(teams, accepted)))


if __name__ == "__main__":
    main(sys.argv)
