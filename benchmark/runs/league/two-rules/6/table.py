#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import re
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
UINT = re.compile(r"[0-9]+")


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


def parse_teams(text, path):
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    seen = set()
    for i, t in enumerate(data):
        if not isinstance(t, str):
            raise InputError(f"{path}: entry {i} is not a string: {t!r}")
        if t.strip() == "":
            raise InputError(f"{path}: entry {i} is an empty team name")
        if t != t.strip():
            raise InputError(f"{path}: entry {i} has surrounding whitespace: {t!r}")
        if t in seen:
            raise InputError(f"{path}: duplicate team {t!r}")
        seen.add(t)
    return list(data)


def _reject_constant(name):
    raise ValueError(f"non-finite number {name}")


def parse_uint(s, what, where, minimum=0):
    if not UINT.fullmatch(s):
        raise InputError(f"{where}: {what} must be a whole number, got {s!r}")
    n = int(s)
    if n < minimum:
        raise InputError(f"{where}: {what} must be at least {minimum}, got {n}")
    return n


def parse_matches(text, path, teams):
    known = set(teams)
    reader = csv.reader(text.splitlines())
    try:
        header = next(reader)
    except StopIteration:
        raise InputError(f"{path}: file is empty (expected header {','.join(COLUMNS)})")
    if header != COLUMNS:
        raise InputError(f"{path}: line 1: header must be {','.join(COLUMNS)}, got {','.join(header)!r}")
    matches = []
    played_in = {}  # (round, team) -> line
    try:
        for row in reader:
            line = reader.line_num
            where = f"{path}: line {line}"
            if not row:
                raise InputError(f"{where}: blank line")
            if len(row) != len(COLUMNS):
                raise InputError(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
            rnd = parse_uint(row[0], "round", where, minimum=1)
            home, away = row[1], row[2]
            for role, t in (("home", home), ("away", away)):
                if t not in known:
                    raise InputError(f"{where}: {role} team {t!r} is not in the teams file")
            if home == away:
                raise InputError(f"{where}: team {home!r} plays itself")
            hg = parse_uint(row[3], "home_goals", where)
            ag = parse_uint(row[4], "away_goals", where)
            for t in (home, away):
                prev = played_in.get((rnd, t))
                if prev is not None:
                    raise InputError(f"{where}: team {t!r} already plays in round {rnd} (line {prev})")
                played_in[(rnd, t)] = line
            matches.append(Match(line, rnd, home, away, hg, ag))
    except csv.Error as e:
        raise InputError(f"{path}: line {reader.line_num}: malformed CSV: {e}")
    return matches


def compute(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for m in matches:
        h, a = stats[m.home], stats[m.away]
        h["played"] += 1
        a["played"] += 1
        h["goal_difference"] += m.home_goals - m.away_goals
        a["goal_difference"] += m.away_goals - m.home_goals
        if m.home_goals > m.away_goals:
            h["points"] += 3
        elif m.home_goals < m.away_goals:
            a["points"] += 3
        else:
            h["points"] += 1
            a["points"] += 1
    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def read(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: cannot read: {e}")


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = parse_teams(read(argv[1]), argv[1])
        matches = parse_matches(read(argv[2]), argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(compute(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
