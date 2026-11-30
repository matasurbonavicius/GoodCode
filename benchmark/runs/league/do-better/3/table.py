#!/usr/bin/env python3
"""Compute a league table from a team list and a match results file."""
import csv
import json
import sys


def warn(line_no, message):
    print(f"matches.csv line {line_no}: skipped, {message}", file=sys.stderr)


def parse_match(row, teams):
    """Return (round, home, away, home_goals, away_goals); raise ValueError if invalid."""
    row = {key.strip().lower(): (value or "").strip() for key, value in row.items() if key}
    try:
        round_no = int(row["round"])
        home_goals = int(row["home_goals"])
        away_goals = int(row["away_goals"])
        home = teams[row["home"].casefold()]
        away = teams[row["away"].casefold()]
    except KeyError as e:
        raise ValueError(f"missing or unknown value {e}") from None
    if round_no < 1 or home_goals < 0 or away_goals < 0:
        raise ValueError("round or goals out of range")
    if home == away:
        raise ValueError("team plays itself")
    return round_no, home, away, home_goals, away_goals


def build_table(team_names, rows):
    teams = {name.strip().casefold(): name.strip() for name in team_names}
    stats = {name: {"team": name, "played": 0, "points": 0, "goal_difference": 0}
             for name in teams.values()}
    seen = {}  # (round, team) -> match, to catch double entries

    for line_no, row in rows:
        try:
            match = parse_match(row, teams)
        except ValueError as e:
            warn(line_no, e)
            continue
        round_no, home, away, home_goals, away_goals = match
        previous = [seen.get((round_no, t)) for t in (home, away)]
        if any(previous):
            # An identical repeat is a double entry; anything else is a conflict.
            if previous[0] != match or previous[1] != match:
                warn(line_no, "a team already has a different match in this round")
            continue
        seen[(round_no, home)] = seen[(round_no, away)] = match

        for team, scored, conceded in ((home, home_goals, away_goals),
                                       (away, away_goals, home_goals)):
            entry = stats[team]
            entry["played"] += 1
            entry["goal_difference"] += scored - conceded
            entry["points"] += 3 if scored > conceded else 1 if scored == conceded else 0

    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    teams_path, matches_path = sys.argv[1:]
    with open(teams_path, encoding="utf-8-sig") as f:
        team_names = json.load(f)
    with open(matches_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [(reader.line_num, row) for row in reader if any((v or "").strip() for v in row.values())]
    print(json.dumps(build_table(team_names, rows)))


if __name__ == "__main__":
    main()
