#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]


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


def parse_whole(text, what, where, minimum):
    if not (text.isascii() and text.isdigit()):
        raise InputError(f"{where}: {what} must be a whole number, got {text!r}")
    value = int(text)
    if value < minimum:
        raise InputError(f"{where}: {what} must be at least {minimum}, got {value}")
    return value


def load_teams(path):
    try:
        with open(path, encoding="utf-8") as f:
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
            raise InputError(f"{path}: item {i} is not a string: {name!r}")
        if not name.strip():
            raise InputError(f"{path}: item {i} is an empty team name")
        if name != name.strip():
            raise InputError(f"{path}: item {i} has surrounding whitespace: {name!r}")
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
    return data


def _reject_constant(name):
    raise ValueError(f"unsupported constant {name}")


def load_matches(path, teams):
    known = set(teams)
    try:
        f = open(path, encoding="utf-8", newline="")
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    matches = []
    busy = {}  # (round, team) -> line
    with f:
        try:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError(f"{path}: file is empty, expected header {','.join(COLUMNS)}")
            if header != COLUMNS:
                raise InputError(
                    f"{path}:1: header must be {','.join(COLUMNS)}, got {','.join(header)}"
                )
            for row in reader:
                line = reader.line_num
                where = f"{path}:{line}"
                if not row:
                    raise InputError(f"{where}: blank line")
                if len(row) != len(COLUMNS):
                    raise InputError(f"{where}: expected {len(COLUMNS)} fields, got {len(row)}")
                rnd_s, home, away, hg_s, ag_s = row
                rnd = parse_whole(rnd_s, "round", where, 1)
                hg = parse_whole(hg_s, "home_goals", where, 0)
                ag = parse_whole(ag_s, "away_goals", where, 0)
                for role, team in (("home", home), ("away", away)):
                    if team not in known:
                        raise InputError(f"{where}: {role} team {team!r} is not in the team list")
                if home == away:
                    raise InputError(f"{where}: team {home!r} plays itself")
                for team in (home, away):
                    if (rnd, team) in busy:
                        raise InputError(
                            f"{where}: team {team!r} already plays in round {rnd} "
                            f"(line {busy[(rnd, team)]})"
                        )
                    busy[(rnd, team)] = line
                matches.append(Match(line, rnd, home, away, hg, ag))
        except csv.Error as e:
            raise InputError(f"{path}: malformed CSV near line {reader.line_num}: {e}")
        except UnicodeDecodeError as e:
            raise InputError(f"{path}: not valid UTF-8: {e}")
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
    return sorted(stats.values(), key=lambda s: (-s["points"], -s["goal_difference"], s["team"]))


def main(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        teams = load_teams(argv[1])
        matches = load_matches(argv[2], teams)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(build_table(teams, matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
