#!/usr/bin/env python3
"""Compute a league table from a team list and a match results file.

usage: table.py teams.json matches.csv

The results are hand-typed, so the input is read leniently: stray whitespace,
letter case, a UTF-8 BOM and blank lines are tolerated. Rows that cannot be
trusted (unknown team, bad number, a team already having a match in that
round, which also covers duplicated rows) are skipped with a warning on stderr.
"""
import csv
import json
import sys

COLUMNS = ("round", "home", "away", "home_goals", "away_goals")


def warn(line_no, reason):
    print(f"warning: matches.csv line {line_no}: skipped, {reason}", file=sys.stderr)


def count(text, minimum):
    value = int(text.strip())
    if value < minimum:
        raise ValueError(f"{value} is below {minimum}")
    return value


def read_matches(path, canonical):
    """Yield (home, away, home_goals, away_goals) for every acceptable row."""
    busy = set()  # (round, team) pairs that already have a match
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None or tuple(h.strip().lower() for h in header) != COLUMNS:
            sys.exit(f"error: {path}: expected header {','.join(COLUMNS)}")
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            line_no = reader.line_num
            if len(row) != len(COLUMNS):
                warn(line_no, f"expected {len(COLUMNS)} columns, got {len(row)}")
                continue
            try:
                rnd = count(row[0], 1)
                home_goals = count(row[3], 0)
                away_goals = count(row[4], 0)
            except ValueError as e:
                warn(line_no, f"bad number ({e})")
                continue
            home = canonical.get(row[1].strip().casefold())
            away = canonical.get(row[2].strip().casefold())
            if home is None or away is None:
                warn(line_no, f"unknown team in {row[1].strip()!r} v {row[2].strip()!r}")
                continue
            if home == away:
                warn(line_no, f"{home} cannot play itself")
                continue
            if (rnd, home) in busy or (rnd, away) in busy:
                warn(line_no, f"{home} or {away} already has a match in round {rnd}")
                continue
            busy.update(((rnd, home), (rnd, away)))
            yield home, away, home_goals, away_goals


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}

    def record(team, scored, conceded):
        s = stats[team]
        s["played"] += 1
        s["goal_difference"] += scored - conceded
        s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0

    for home, away, home_goals, away_goals in matches:
        record(home, home_goals, away_goals)
        record(away, away_goals, home_goals)

    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    teams_path, matches_path = argv[1:]
    try:
        with open(teams_path, encoding="utf-8-sig") as f:
            teams = json.load(f)
        canonical = {t.strip().casefold(): t for t in teams}
        table = build_table(teams, read_matches(matches_path, canonical))
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
    print(json.dumps(table))


if __name__ == "__main__":
    main(sys.argv)
