#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv

All input is parsed into typed values at the boundary; any problem is
reported with its location and the program exits with status 1 and no output.
"""
import csv
import json
import re
import sys
from dataclasses import dataclass

HEADER = ["round", "home", "away", "home_goals", "away_goals"]
_DIGITS = re.compile(r"[0-9]+")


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
        with open(path, encoding="utf-8") as f:
            data = json.load(f, parse_constant=_reject_constant)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror or e}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    if not data:
        raise InputError(f"{path}: the team list is empty")
    seen = set()
    for i, name in enumerate(data):
        if not isinstance(name, str):
            raise InputError(f"{path}: entry {i} is not a string: {name!r}")
        if name == "" or name != name.strip():
            raise InputError(
                f"{path}: entry {i} is empty or has surrounding whitespace: {name!r}"
            )
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
    return data


def _reject_constant(name):
    raise ValueError(f"non-finite number {name} not allowed")


def _whole_number(text, what, minimum, where):
    if not _DIGITS.fullmatch(text):
        raise InputError(f"{where}: {what} must be a whole number, got {text!r}")
    value = int(text)
    if value < minimum:
        raise InputError(f"{where}: {what} must be at least {minimum}, got {value}")
    return value


def parse_matches(path, teams):
    known = set(teams)
    matches = []
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror or e}")
    except (csv.Error, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid CSV: {e}")

    if not rows:
        raise InputError(f"{path}: file is empty (missing header)")
    if rows[0] != HEADER:
        raise InputError(
            f"{path}: line 1: header must be {','.join(HEADER)}, got {','.join(rows[0])!r}"
        )

    played_in_round = {}  # (round, team) -> line of the match
    for idx, row in enumerate(rows[1:], start=2):  # idx = record number
        where = f"{path}: record {idx}"
        if len(row) != len(HEADER):
            raise InputError(
                f"{where}: expected {len(HEADER)} columns, got {len(row)}: {row!r}"
            )
        rnd_s, home, away, hg_s, ag_s = row
        rnd = _whole_number(rnd_s, "round", 1, where)
        for role, team in (("home", home), ("away", away)):
            if team not in known:
                raise InputError(f"{where}: {role} team {team!r} is not in the team list")
        if home == away:
            raise InputError(f"{where}: team {home!r} cannot play itself")
        hg = _whole_number(hg_s, "home_goals", 0, where)
        ag = _whole_number(ag_s, "away_goals", 0, where)
        for team in (home, away):
            key = (rnd, team)
            if key in played_in_round:
                raise InputError(
                    f"{where}: team {team!r} already plays in round {rnd} "
                    f"(record {played_in_round[key]})"
                )
            played_in_round[key] = idx
        matches.append(Match(idx, rnd, home, away, hg, ag))
    return matches


def compute(teams, matches):
    table = {t: {"team": t, "played": 0, "points": 0, "goal_difference": 0} for t in teams}
    for m in matches:
        for team, scored, conceded in (
            (m.home, m.home_goals, m.away_goals),
            (m.away, m.away_goals, m.home_goals),
        ):
            row = table[team]
            row["played"] += 1
            row["goal_difference"] += scored - conceded
            row["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return sorted(
        table.values(),
        key=lambda r: (-r["points"], -r["goal_difference"], r["team"]),
    )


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
    print(json.dumps(compute(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
