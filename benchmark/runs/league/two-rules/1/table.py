#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import re
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
WHOLE = re.compile(r"[0-9]+")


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
            data = json.load(f, parse_constant=_reject_constant)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    if not data:
        raise InputError(f"{path}: team list is empty")
    seen = set()
    for i, name in enumerate(data):
        if not isinstance(name, str):
            raise InputError(f"{path}: item {i}: team name must be a string, got {data[i]!r}")
        if not name.strip():
            raise InputError(f"{path}: item {i}: team name is empty")
        if name != name.strip():
            raise InputError(f"{path}: item {i}: team name {name!r} has surrounding whitespace")
        if name in seen:
            raise InputError(f"{path}: item {i}: duplicate team {name!r}")
        seen.add(name)
    return data


def _reject_constant(s):
    raise ValueError(f"non-finite number {s}")


def _whole(text, what, minimum):
    if not WHOLE.fullmatch(text):
        raise ValueError(f"{what} must be a whole number, got {text!r}")
    n = int(text)
    if n < minimum:
        raise ValueError(f"{what} must be at least {minimum}, got {n}")
    return n


def parse_row(line, row, teams):
    if len(row) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    rnd_s, home, away, hg_s, ag_s = (c.strip() for c in row)
    rnd = _whole(rnd_s, "round", 1)
    for role, t in (("home", home), ("away", away)):
        if t not in teams:
            raise ValueError(f"{role} team {t!r} is not in the teams list")
    if home == away:
        raise ValueError(f"team {home!r} cannot play itself")
    return Match(line, rnd, home, away,
                 _whole(hg_s, "home_goals", 0), _whole(ag_s, "away_goals", 0))


def parse_matches(path, teams):
    team_set = set(teams)
    errors, matches, played_in = [], [], {}
    try:
        f = open(path, encoding="utf-8-sig", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty (missing header)")
            if [h.strip() for h in header] != COLUMNS:
                raise InputError(f"{path}: header must be {','.join(COLUMNS)}, got {','.join(header)}")
            for row in reader:
                line = reader.line_num
                if not row:
                    errors.append(f"{path}:{line}: blank line")
                    continue
                try:
                    m = parse_row(line, row, team_set)
                except ValueError as e:
                    errors.append(f"{path}:{line}: {e}")
                    continue
                clash = False
                for t in (m.home, m.away):
                    first = played_in.get((m.round, t))
                    if first is not None:
                        errors.append(f"{path}:{line}: team {t!r} already has a match in round "
                                      f"{m.round} (line {first})")
                        clash = True
                if clash:
                    continue
                played_in[(m.round, m.home)] = played_in[(m.round, m.away)] = line
                matches.append(m)
        except (csv.Error, UnicodeDecodeError) as e:
            raise InputError(f"{path}: invalid CSV: {e}")
    if errors:
        raise InputError("\n".join(errors))
    return matches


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
