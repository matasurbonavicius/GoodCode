"""Compute a league table from teams.json and matches.csv.

Usage: python3 table.py teams.json matches.csv

The match file is hand-typed, so rows are normalised (whitespace, case) and
rows that cannot be trusted are skipped with a warning on stderr: malformed
rows, unknown teams, and repeat entries for a team in a round that it has
already played (the first entry wins).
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


def parse_match(row, teams):
    """Return (round, home, away, home_goals, away_goals) or raise ValueError."""
    if None in row or None in row.values():
        raise ValueError("wrong number of fields")
    rnd = parse_count(row["round"], 1)
    names = []
    for column in ("home", "away"):
        name = teams.get(row[column].strip().casefold())
        if name is None:
            raise ValueError(f"unknown team {row[column]!r}")
        names.append(name)
    if names[0] == names[1]:
        raise ValueError("team plays itself")
    return (rnd, *names, parse_count(row["home_goals"], 0), parse_count(row["away_goals"], 0))


def read_matches(path, teams):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        reader.fieldnames = [name.strip().casefold() for name in reader.fieldnames or []]
        if reader.fieldnames != list(COLUMNS):
            sys.exit(f"{path}: expected columns {', '.join(COLUMNS)}")
        for row in reader:
            if not any((v or "").strip() for v in row.values() if v is not None):
                continue
            try:
                yield parse_match(row, teams)
            except (ValueError, AttributeError) as e:
                print(f"{path}:{reader.line_num}: skipped: {e}", file=sys.stderr)


def build_table(team_names, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in team_names}
    busy = set()  # (round, team) pairs already used
    for rnd, home, away, home_goals, away_goals in matches:
        if (rnd, home) in busy or (rnd, away) in busy:
            print(f"round {rnd}: skipped repeat match {home} v {away}", file=sys.stderr)
            continue
        busy.update(((rnd, home), (rnd, away)))
        for team, scored, conceded in ((home, home_goals, away_goals), (away, away_goals, home_goals)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python3 table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        team_names = json.load(f)
    teams = {name.strip().casefold(): name for name in team_names}
    print(json.dumps(build_table(team_names, read_matches(sys.argv[2], teams))))


if __name__ == "__main__":
    main()
