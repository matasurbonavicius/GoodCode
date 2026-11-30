#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv."""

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
        home = teams[row["home"].strip().casefold()]
        away = teams[row["away"].strip().casefold()]
        if home == away:
            raise ValueError("a team cannot play itself")
        return (
            parse_count(row["round"], 1),
            home,
            away,
            parse_count(row["home_goals"], 0),
            parse_count(row["away_goals"], 0),
        )
    except KeyError:
        raise ValueError("unknown team") from None
    except AttributeError:  # a short row leaves missing fields as None
        raise ValueError("missing field") from None


def build_table(team_names, rows):
    # Lookup is forgiving about case and surrounding spaces in typed names.
    teams = {name.strip().casefold(): name for name in team_names}
    stats = {name: {"team": name, "played": 0, "points": 0, "goal_difference": 0}
             for name in team_names}
    seen = set()  # (round, team) pairs already counted

    for line, row in rows:
        try:
            rnd, home, away, home_goals, away_goals = parse_match(row, teams)
            if (rnd, home) in seen or (rnd, away) in seen:
                raise ValueError("team already has a match in this round")
        except (ValueError, TypeError) as err:
            print(f"matches.csv line {line}: skipped ({err})", file=sys.stderr)
            continue

        seen.update([(rnd, home), (rnd, away)])
        for team, scored, conceded in ((home, home_goals, away_goals),
                                       (away, away_goals, home_goals)):
            entry = stats[team]
            entry["played"] += 1
            entry["goal_difference"] += scored - conceded
            entry["points"] += 3 if scored > conceded else 1 if scored == conceded else 0

    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8-sig") as f:
        team_names = json.load(f)
    with open(argv[2], newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [name.strip().casefold() for name in reader.fieldnames or []]
        rows = ((reader.line_num, row) for row in reader if any(row.values()))
        table = build_table(team_names, rows)
    print(json.dumps(table))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
