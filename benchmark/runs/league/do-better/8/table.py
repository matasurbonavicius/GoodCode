#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv.

Input is hand-typed, so rows are cleaned leniently (whitespace, letter case,
blank lines, exact duplicates). Rows that cannot be trusted are skipped with a
warning on stderr.
"""
import csv
import json
import sys

COLUMNS = ("round", "home", "away", "home_goals", "away_goals")


def parse_count(text, minimum):
    value = int(text.strip())
    if value < minimum:
        raise ValueError(f"{value} is below {minimum}")
    return value


def parse_row(row, teams):
    """Return (round, home, away, home_goals, away_goals) with canonical team names."""
    if None in row or any(row[c] is None for c in COLUMNS):
        raise ValueError("wrong number of columns")
    home = teams.get(row["home"].strip().casefold())
    away = teams.get(row["away"].strip().casefold())
    if home is None or away is None:
        raise ValueError("unknown team")
    if home == away:
        raise ValueError("team plays itself")
    return (
        parse_count(row["round"], 1),
        home,
        away,
        parse_count(row["home_goals"], 0),
        parse_count(row["away_goals"], 0),
    )


def read_matches(path, teams):
    seen = set()
    busy = set()  # (round, team) pairs already used
    matches = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [name.strip().casefold() for name in reader.fieldnames or []]
        if not set(COLUMNS) <= set(reader.fieldnames):
            sys.exit(f"{path}: expected columns {', '.join(COLUMNS)}")
        for row in reader:
            line = reader.line_num
            if not any((v or "").strip() for v in row.values() if v is not None):
                continue
            try:
                match = parse_row(row, teams)
            except ValueError as e:
                print(f"line {line}: skipped ({e})", file=sys.stderr)
                continue
            if match in seen:
                print(f"line {line}: skipped (duplicate)", file=sys.stderr)
                continue
            rnd, home, away = match[:3]
            if (rnd, home) in busy or (rnd, away) in busy:
                print(f"line {line}: skipped (team already plays in round {rnd})", file=sys.stderr)
                continue
            seen.add(match)
            busy.update([(rnd, home), (rnd, away)])
            matches.append(match)
    return matches


def build_table(names, matches):
    stats = {n: {"team": n, "played": 0, "points": 0, "goal_difference": 0} for n in names}
    for _, home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        names = json.load(f)
    teams = {n.strip().casefold(): n for n in names}
    matches = read_matches(sys.argv[2], teams)
    print(json.dumps(build_table(names, matches)))


if __name__ == "__main__":
    main()
