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
    if not data:
        raise InputError(f"{path}: team list is empty")
    seen = set()
    for i, t in enumerate(data):
        if not isinstance(t, str):
            raise InputError(f"{path}: entry {i}: team name must be a string, got {t!r}")
        if not t.strip():
            raise InputError(f"{path}: entry {i}: team name is empty")
        if t != t.strip():
            raise InputError(f"{path}: entry {i}: team name {t!r} has surrounding whitespace")
        if t in seen:
            raise InputError(f"{path}: entry {i}: duplicate team {t!r}")
        seen.add(t)
    return data


def parse_int(text, what, minimum):
    if not INT_RE.fullmatch(text):
        raise ValueError(f"{what} must be a whole number, got {text!r}")
    n = int(text)
    if n < minimum:
        raise ValueError(f"{what} must be at least {minimum}, got {n}")
    return n


def parse_row(cells, teams):
    if len(cells) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} columns, got {len(cells)}")
    r, home, away, hg, ag = (c.strip() for c in cells)
    rnd = parse_int(r, "round", 1)
    for label, name in (("home", home), ("away", away)):
        if name not in teams:
            raise ValueError(f"{label} team {name!r} is not in the team list")
    if home == away:
        raise ValueError(f"team {home!r} cannot play itself")
    return Match(rnd, home, away,
                 parse_int(hg, "home_goals", 0), parse_int(ag, "away_goals", 0))


def parse_matches(path, teams):
    team_set = set(teams)
    matches, errors = [], []
    played_in = {}  # (round, team) -> line number
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty (expected header {','.join(COLUMNS)})")
            if [h.strip() for h in header] != COLUMNS:
                raise InputError(f"{path}: line 1: header must be {','.join(COLUMNS)}, got {','.join(header)}")
            for cells in reader:
                line = reader.line_num
                if not cells:  # blank line
                    errors.append(f"{path}: line {line}: blank line")
                    continue
                try:
                    m = parse_row(cells, team_set)
                except ValueError as e:
                    errors.append(f"{path}: line {line}: {e}")
                    continue
                clash = False
                for t in (m.home, m.away):
                    prev = played_in.get((m.round, t))
                    if prev is not None:
                        errors.append(f"{path}: line {line}: team {t!r} already plays in round {m.round} (line {prev})")
                        clash = True
                if clash:
                    continue
                played_in[(m.round, m.home)] = line
                played_in[(m.round, m.away)] = line
                matches.append(m)
        except csv.Error as e:
            raise InputError(f"{path}: line {reader.line_num}: malformed CSV: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return matches


def build_table(teams, matches):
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
    return sorted(stats.values(),
                  key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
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
