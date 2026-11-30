#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import re
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
DIGITS = re.compile(r"[0-9]+")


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
            raw = json.load(f, parse_constant=_reject_constant)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(raw, list):
        raise InputError(f"{path}: expected a JSON array of team names")
    if not raw:
        raise InputError(f"{path}: team list is empty")
    seen = set()
    for i, name in enumerate(raw):
        if not isinstance(name, str):
            raise InputError(f"{path}: entry {i} is not a string: {name!r}")
        if name != name.strip() or not name:
            raise InputError(
                f"{path}: entry {i} is empty or has surrounding whitespace: {name!r}"
            )
        if name in seen:
            raise InputError(f"{path}: duplicate team {name!r}")
        seen.add(name)
    return raw


def _reject_constant(c):
    raise ValueError(f"invalid constant {c}")


def parse_count(text, what, where, minimum):
    s = text.strip()
    if not DIGITS.fullmatch(s):
        raise InputError(f"{where}: {what} must be a whole number, got {text!r}")
    n = int(s)
    if n < minimum:
        raise InputError(f"{where}: {what} must be at least {minimum}, got {n}")
    return n


def parse_matches(path, teams):
    known = set(teams)
    matches = []
    played_in_round = {}  # (round, team) -> line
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
                raise InputError(
                    f"{path}: line 1: header must be {','.join(COLUMNS)}, "
                    f"got {','.join(header)!r}"
                )
            for row in reader:
                line = reader.line_num
                where = f"{path}: line {line}"
                if not row:
                    raise InputError(f"{where}: blank line")
                if len(row) != len(COLUMNS):
                    raise InputError(
                        f"{where}: expected {len(COLUMNS)} columns, got {len(row)}"
                    )
                rnd = parse_count(row[0], "round", where, 1)
                home, away = row[1].strip(), row[2].strip()
                for role, team in (("home", home), ("away", away)):
                    if team not in known:
                        raise InputError(
                            f"{where}: {role} team {team!r} is not in the teams file"
                        )
                if home == away:
                    raise InputError(f"{where}: team {home!r} plays itself")
                hg = parse_count(row[3], "home_goals", where, 0)
                ag = parse_count(row[4], "away_goals", where, 0)
                for team in (home, away):
                    prev = played_in_round.get((rnd, team))
                    if prev is not None:
                        raise InputError(
                            f"{where}: team {team!r} already plays in round {rnd} "
                            f"(line {prev})"
                        )
                    played_in_round[(rnd, team)] = line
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
    return sorted(
        stats.values(),
        key=lambda s: (-s["points"], -s["goal_difference"], s["team"]),
    )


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
