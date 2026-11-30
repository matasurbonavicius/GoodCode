#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv

All input is parsed into typed values at the boundary; any problem is
reported with its location and the program exits with status 1 without
printing a table.
"""
import csv
import json
import sys
from dataclasses import dataclass

HEADER = ["round", "home", "away", "home_goals", "away_goals"]


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    round: int
    home: str
    away: str
    home_goals: int
    away_goals: int


def parse_count(text, what, minimum):
    s = text.strip()
    if not (s and s.isascii() and s.isdigit()):
        raise InputError(f"{what} must be a whole number, got {text!r}")
    n = int(s)
    if n < minimum:
        raise InputError(f"{what} must be at least {minimum}, got {n}")
    return n


def read_text(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: cannot read: {e}")


def parse_teams(path):
    text = read_text(path)
    try:
        data = json.loads(
            text,
            parse_constant=lambda c: (_ for _ in ()).throw(
                ValueError(f"invalid constant {c}")),
        )
    except ValueError as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON list of team names")
    teams = []
    seen = set()
    for i, name in enumerate(data):
        if not isinstance(name, str):
            raise InputError(f"{path}: entry {i} is not a string: {name!r}")
        if not name.strip():
            raise InputError(f"{path}: entry {i} is an empty team name")
        if name != name.strip():
            raise InputError(
                f"{path}: entry {i} has surrounding whitespace: {name!r}")
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
        teams.append(name)
    return teams


def parse_matches(path, teams):
    known = set(teams)
    text = read_text(path)
    rows = list(csv.reader(text.splitlines()))
    if not rows:
        raise InputError(f"{path}: file is empty (missing header)")
    header = [c.strip() for c in rows[0]]
    if header != HEADER:
        raise InputError(
            f"{path}: line 1: header must be {','.join(HEADER)}, "
            f"got {','.join(rows[0])!r}")

    matches = []
    played_in_round = {}  # (round, team) -> line number
    errors = []
    for lineno, row in enumerate(rows[1:], start=2):
        try:
            if len(row) != len(HEADER):
                raise InputError(
                    f"expected {len(HEADER)} columns, got {len(row)}")
            rnd = parse_count(row[0], "round", 1)
            home, away = row[1].strip(), row[2].strip()
            for side, team in (("home", home), ("away", away)):
                if team not in known:
                    raise InputError(f"{side} team {team!r} is not in {teams_name}")
            if home == away:
                raise InputError(f"team {home!r} plays itself")
            hg = parse_count(row[3], "home_goals", 0)
            ag = parse_count(row[4], "away_goals", 0)
            for team in (home, away):
                prev = played_in_round.get((rnd, team))
                if prev is not None:
                    raise InputError(
                        f"team {team!r} already plays in round {rnd} "
                        f"(line {prev})")
            played_in_round[(rnd, home)] = lineno
            played_in_round[(rnd, away)] = lineno
            matches.append(Match(rnd, home, away, hg, ag))
        except InputError as e:
            errors.append(f"{path}: line {lineno}: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return matches


teams_name = "teams file"


def build_table(teams, matches):
    stats = {t: {"played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for m in matches:
        for team, scored, conceded in (
            (m.home, m.home_goals, m.away_goals),
            (m.away, m.away_goals, m.home_goals),
        ):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    rows = [{"team": t, **s} for t, s in stats.items()]
    rows.sort(key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))
    return rows


def main(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = parse_teams(argv[1])
        matches = parse_matches(argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
