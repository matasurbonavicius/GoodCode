#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import sys
from dataclasses import dataclass


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    line: int
    round: int
    home: str
    away: str
    home_goals: int
    away_goals: int


def parse_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except ValueError as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON list of team names")
    teams = []
    seen = set()
    for i, t in enumerate(data):
        if not isinstance(t, str):
            raise InputError(f"{path}: entry {i} is not a string: {t!r}")
        if not t.strip():
            raise InputError(f"{path}: entry {i} is an empty team name")
        if t != t.strip():
            raise InputError(f"{path}: entry {i} {t!r} has surrounding whitespace")
        if t in seen:
            raise InputError(f"{path}: duplicate team {t!r}")
        seen.add(t)
        teams.append(t)
    return teams


def parse_count(text, what, minimum):
    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"{what} must be a whole number, got {text!r}")
    n = int(text)
    if n < minimum:
        raise ValueError(f"{what} must be at least {minimum}, got {n}")
    return n


HEADER = ["round", "home", "away", "home_goals", "away_goals"]


def parse_matches(path, teams):
    known = set(teams)
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    matches = []
    errors = []
    with f:
        reader = csv.reader(f)
        try:
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty (expected header {','.join(HEADER)})")
            if [h.strip() for h in header] != HEADER:
                raise InputError(f"{path}: line 1: header must be {','.join(HEADER)}, got {','.join(header)}")
            played = {}  # (round, team) -> line
            for row in reader:
                line = reader.line_num
                try:
                    m = parse_row(row, line, known)
                    for team in (m.home, m.away):
                        key = (m.round, team)
                        if key in played:
                            raise ValueError(
                                f"team {team!r} already plays in round {m.round} (line {played[key]})")
                    played[(m.round, m.home)] = line
                    played[(m.round, m.away)] = line
                    matches.append(m)
                except ValueError as e:
                    errors.append(f"{path}: line {line}: {e}")
        except csv.Error as e:
            raise InputError(f"{path}: line {reader.line_num}: malformed CSV: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return matches


def parse_row(row, line, known):
    if len(row) != len(HEADER):
        raise ValueError(f"expected {len(HEADER)} fields, got {len(row)}")
    rnd, home, away, hg, ag = (c.strip() for c in row)
    r = parse_count(rnd, "round", 1)
    for side, name in (("home", home), ("away", away)):
        if name not in known:
            raise ValueError(f"{side} team {name!r} is not in the teams list")
    if home == away:
        raise ValueError(f"team {home!r} cannot play itself")
    return Match(line, r, home, away,
                 parse_count(hg, "home_goals", 0), parse_count(ag, "away_goals", 0))


def build_table(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for m in matches:
        for team, scored, conceded in ((m.home, m.home_goals, m.away_goals),
                                       (m.away, m.away_goals, m.home_goals)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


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
