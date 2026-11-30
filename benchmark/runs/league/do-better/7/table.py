#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv."""
import csv
import json
import sys


class InputError(Exception):
    pass


def key(name):
    return name.strip().casefold()


def load_teams(path):
    with open(path, encoding="utf-8-sig") as f:
        names = json.load(f)
    teams = {}
    for name in names:
        if key(name) in teams:
            raise InputError(f"{path}: duplicate team {name!r}")
        teams[key(name)] = name
    return teams


def parse_count(text, line, column):
    text = text.strip()
    if not text.isascii() or not text.isdigit():
        raise InputError(f"matches.csv line {line}: bad {column} {text!r}")
    return int(text)


def load_matches(path, teams):
    """Return matches as (home, away, home_goals, away_goals) tuples.

    Rows are matched to teams ignoring case and surrounding whitespace. An exact
    repeat of an earlier row (same round, teams and score) is a double entry and
    is ignored. Anything else that is wrong is reported rather than guessed at.
    """
    matches = []
    seen = {}  # (round, team) -> row it came from
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None or [h.strip().lower() for h in header] != [
            "round", "home", "away", "home_goals", "away_goals",
        ]:
            raise InputError(f"{path}: unexpected header {header!r}")
        for row in reader:
            line = reader.line_num
            if not any(cell.strip() for cell in row):
                continue
            if len(row) != 5:
                raise InputError(f"{path} line {line}: expected 5 columns, got {len(row)}")
            rnd = parse_count(row[0], line, "round")
            if rnd < 1:
                raise InputError(f"{path} line {line}: round must be 1 or more")
            try:
                home, away = (teams[key(name)] for name in row[1:3])
            except KeyError as e:
                raise InputError(f"{path} line {line}: unknown team {e.args[0]!r}") from None
            if home == away:
                raise InputError(f"{path} line {line}: {home} plays itself")
            match = (home, away, parse_count(row[3], line, "home_goals"),
                     parse_count(row[4], line, "away_goals"))
            earlier = {seen.get((rnd, home)), seen.get((rnd, away))} - {None}
            if earlier == {match}:
                continue
            if earlier:
                raise InputError(f"{path} line {line}: conflicts with another match in round {rnd}")
            seen[(rnd, home)] = seen[(rnd, away)] = match
            matches.append(match)
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in teams.values()}
    for home, away, home_goals, away_goals in matches:
        for team, scored, conceded in ((home, home_goals, away_goals),
                                       (away, away_goals, home_goals)):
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
        table = build_table(teams, load_matches(argv[2], teams))
    except (InputError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(table))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
