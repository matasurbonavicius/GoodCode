#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv."""

import csv
import json
import sys

COLUMNS = ("round", "home", "away", "home_goals", "away_goals")


def parse_count(text, minimum):
    value = int(text.strip())
    if value < minimum:
        raise ValueError(f"{value} is below {minimum}")
    return value


def parse_match(row, teams_by_key):
    """Return (round, home, away, home_goals, away_goals) or raise ValueError."""
    if None in row or any(row.get(c) is None for c in COLUMNS):
        raise ValueError("wrong number of fields")
    round_no = parse_count(row["round"], 1)
    home = teams_by_key.get(row["home"].strip().casefold())
    away = teams_by_key.get(row["away"].strip().casefold())
    if home is None or away is None:
        raise ValueError("unknown team")
    if home == away:
        raise ValueError("team plays itself")
    return (round_no, home, away,
            parse_count(row["home_goals"], 0), parse_count(row["away_goals"], 0))


def read_matches(path, teams):
    teams_by_key = {t.casefold(): t for t in teams}
    seen = set()  # (round, team) pairs already used
    matches = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [n.strip().casefold() for n in reader.fieldnames or []]
        if not set(COLUMNS) <= set(reader.fieldnames):
            sys.exit(f"error: {path} must have columns {', '.join(COLUMNS)}")
        for row in reader:
            line = reader.line_num
            if not any((v or "").strip() for v in row.values() if v is not None):
                continue  # blank line
            try:
                match = parse_match(row, teams_by_key)
                round_no, home, away = match[:3]
                if (round_no, home) in seen or (round_no, away) in seen:
                    raise ValueError("team already plays in this round")
            except ValueError as e:
                print(f"warning: {path} line {line} skipped: {e}", file=sys.stderr)
                continue
            seen.update([(round_no, home), (round_no, away)])
            matches.append(match)
    return matches


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in teams}
    for _, home, away, home_goals, away_goals in matches:
        for team, scored, conceded in ((home, home_goals, away_goals),
                                       (away, away_goals, home_goals)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    teams_path, matches_path = sys.argv[1:]
    try:
        with open(teams_path, encoding="utf-8-sig") as f:
            teams = list(dict.fromkeys(json.load(f)))
        matches = read_matches(matches_path, teams)
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
    print(json.dumps(build_table(teams, matches)))


if __name__ == "__main__":
    main()
