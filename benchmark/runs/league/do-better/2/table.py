"""Compute a league table from teams.json and matches.csv.

Usage: python3 table.py teams.json matches.csv

The match file is hand-typed, so bad rows are skipped with a warning on
stderr instead of aborting: unparsable or out-of-range values, unknown
teams, a team playing itself, and a team appearing twice in one round
(the first row wins, which also drops exact duplicates).
Team names are matched ignoring surrounding whitespace and letter case.
"""
import csv
import json
import sys


def parse_count(text, minimum):
    value = int(text.strip())
    if value < minimum:
        raise ValueError(f"{value} is below {minimum}")
    return value


def parse_match(row, teams):
    """Return (round, home, away, home_goals, away_goals); raise ValueError if invalid."""
    try:
        rnd = parse_count(row["round"], 1)
        home_goals = parse_count(row["home_goals"], 0)
        away_goals = parse_count(row["away_goals"], 0)
        home = teams[row["home"].strip().casefold()]
        away = teams[row["away"].strip().casefold()]
    except (KeyError, AttributeError, ValueError) as err:
        raise ValueError(f"invalid or missing value ({err!r})") from None
    if home == away:
        raise ValueError("team plays itself")
    return rnd, home, away, home_goals, away_goals


def build_table(team_names, rows):
    teams = {name.strip().casefold(): name for name in team_names}
    stats = {name: {"team": name, "played": 0, "points": 0, "goal_difference": 0}
             for name in teams.values()}
    played_in_round = set()

    for line, row in rows:
        try:
            rnd, home, away, home_goals, away_goals = parse_match(row, teams)
            if (rnd, home) in played_in_round or (rnd, away) in played_in_round:
                raise ValueError(f"team already has a match in round {rnd}")
        except ValueError as err:
            print(f"warning: skipping line {line}: {err}", file=sys.stderr)
            continue
        played_in_round.update([(rnd, home), (rnd, away)])

        for team, scored, conceded in ((home, home_goals, away_goals),
                                       (away, away_goals, home_goals)):
            entry = stats[team]
            entry["played"] += 1
            entry["goal_difference"] += scored - conceded
            entry["points"] += 3 if scored > conceded else int(scored == conceded)

    return sorted(stats.values(),
                  key=lambda e: (-e["points"], -e["goal_difference"], e["team"]))


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(argv[1], encoding="utf-8-sig") as f:
        team_names = json.load(f)
    with open(argv[2], newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        rows = [(reader.line_num, row) for row in reader if any(row.values())]
    print(json.dumps(build_table(team_names, rows)))


if __name__ == "__main__":
    main(sys.argv)
