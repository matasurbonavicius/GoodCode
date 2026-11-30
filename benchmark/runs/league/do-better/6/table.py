#!/usr/bin/env python3
"""Compute a league table from teams.json and matches.csv.

The match file is hand-typed, so it is read leniently: stray whitespace, a BOM,
blank lines and team names in the wrong case are accepted, and exact repeats of
a match are counted once. Rows that cannot be trusted (unknown teams, bad
numbers, a team playing twice in a round with different results) are skipped
with a warning on stderr.
"""
import csv
import json
import sys

COLUMNS = ("round", "home", "away", "home_goals", "away_goals")


def parse_count(text, minimum=0):
    value = int(text.strip())
    if value < minimum:
        raise ValueError(f"{value} is below {minimum}")
    return value


def parse_row(row, teams):
    """Return (round, home, away, home_goals, away_goals) or raise ValueError."""
    if None in row or any(row[c] is None for c in COLUMNS):
        raise ValueError("wrong number of columns")
    names = {}
    for side in ("home", "away"):
        key = row[side].strip().casefold()
        if key not in teams:
            raise ValueError(f"unknown team {row[side].strip()!r}")
        names[side] = teams[key]
    if names["home"] == names["away"]:
        raise ValueError("a team cannot play itself")
    return (
        parse_count(row["round"], 1),
        names["home"],
        names["away"],
        parse_count(row["home_goals"]),
        parse_count(row["away_goals"]),
    )


def read_matches(path, teams):
    seen = {}  # (round, team) -> match, to detect repeated entries
    matches = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [n.strip().casefold() for n in reader.fieldnames or []]
        if not set(COLUMNS) <= set(reader.fieldnames):
            sys.exit(f"{path}: expected columns {', '.join(COLUMNS)}")
        for row in reader:
            if not any((v or "").strip() for v in row.values() if v is not None):
                continue
            line = reader.line_num
            try:
                match = parse_row(row, teams)
            except ValueError as e:
                print(f"{path}:{line}: skipped: {e}", file=sys.stderr)
                continue
            clash = [seen[(match[0], t)] for t in match[1:3] if (match[0], t) in seen]
            if clash:
                if any(c != match for c in clash):
                    print(f"{path}:{line}: skipped: conflicts with an earlier "
                          f"match in round {match[0]}", file=sys.stderr)
                continue  # exact repeat, or conflict already reported
            seen[(match[0], match[1])] = seen[(match[0], match[2])] = match
            matches.append(match)
    return matches


def build_table(team_names, matches):
    table = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0}
             for t in team_names}
    for _, home, away, hg, ag in matches:
        for team, scored, conceded in ((home, hg, ag), (away, ag, hg)):
            row = table[team]
            row["played"] += 1
            row["goal_difference"] += scored - conceded
            row["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(table.values(),
                  key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        team_names = json.load(f)
    teams = {name.strip().casefold(): name for name in team_names}
    json.dump(build_table(team_names, read_matches(sys.argv[2], teams)), sys.stdout)
    print()


if __name__ == "__main__":
    main()
