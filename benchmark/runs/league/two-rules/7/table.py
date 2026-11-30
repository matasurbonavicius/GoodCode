#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import re
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
INT_RE = re.compile(r"[0-9]+")


class InputError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    round: int
    home: str
    away: str
    home_goals: int
    away_goals: int


def parse_teams(text, source):
    try:
        data = json.loads(text)
    except ValueError as e:
        raise InputError(f"{source}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{source}: expected a JSON list of team names")
    if not data:
        raise InputError(f"{source}: team list is empty")
    seen = set()
    for i, t in enumerate(data):
        if not isinstance(t, str):
            raise InputError(f"{source}: item {i} is not a string: {t!r}")
        if t != t.strip() or not t:
            raise InputError(f"{source}: item {i} is empty or has surrounding whitespace: {t!r}")
        if t in seen:
            raise InputError(f"{source}: duplicate team {t!r}")
        seen.add(t)
    return list(data)


def parse_int(value, field, where, minimum):
    v = value.strip()
    if not INT_RE.fullmatch(v):
        raise InputError(f"{where}: {field} must be a whole number, got {value!r}")
    n = int(v)
    if n < minimum:
        raise InputError(f"{where}: {field} must be at least {minimum}, got {n}")
    return n


def parse_matches(text, teams, source):
    known = set(teams)
    reader = csv.reader(text.splitlines())
    try:
        header = next(reader)
    except StopIteration:
        raise InputError(f"{source}: file is empty (missing header)")
    if [h.strip() for h in header] != COLUMNS:
        raise InputError(f"{source}: header must be {','.join(COLUMNS)}, got {','.join(header)!r}")
    matches = []
    busy = {}  # (round, team) -> line number
    for row in reader:
        line = reader.line_num
        where = f"{source}:{line}"
        if not row:
            raise InputError(f"{where}: blank line")
        if len(row) != len(COLUMNS):
            raise InputError(f"{where}: expected {len(COLUMNS)} columns, got {len(row)}")
        rnd = parse_int(row[0], "round", where, 1)
        home, away = row[1].strip(), row[2].strip()
        for field, team in (("home", home), ("away", away)):
            if team not in known:
                raise InputError(f"{where}: {field} team {team!r} is not in the team list")
        if home == away:
            raise InputError(f"{where}: team {home!r} plays itself")
        hg = parse_int(row[3], "home_goals", where, 0)
        ag = parse_int(row[4], "away_goals", where, 0)
        for team in (home, away):
            if (rnd, team) in busy:
                raise InputError(
                    f"{where}: team {team!r} already plays in round {rnd} (line {busy[(rnd, team)]})")
            busy[(rnd, team)] = line
        matches.append(Match(rnd, home, away, hg, ag))
    return matches


def compute(teams, matches):
    stats = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for m in matches:
        for team, gf, ga in ((m.home, m.home_goals, m.away_goals),
                             (m.away, m.away_goals, m.home_goals)):
            s = stats[team]
            s["played"] += 1
            s["goal_difference"] += gf - ga
            s["points"] += 3 if gf > ga else 1 if gf == ga else 0
    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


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
        matches = parse_matches(read(argv[2]), teams, argv[2])
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(compute(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
