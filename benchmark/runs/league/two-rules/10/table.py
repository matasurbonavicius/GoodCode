#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import re
import sys
from dataclasses import dataclass

HEADER = ["round", "home", "away", "home_goals", "away_goals"]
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
            data = json.load(f)
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except (ValueError, UnicodeDecodeError) as e:
        raise InputError(f"{path}: invalid JSON: {e}")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a JSON list of team names")
    seen = set()
    for i, t in enumerate(data):
        if not isinstance(t, str):
            raise InputError(f"{path}: item {i} is not a string: {t!r}")
        if t.strip() == "":
            raise InputError(f"{path}: item {i} is an empty team name")
        if t != t.strip():
            raise InputError(f"{path}: item {i} has surrounding whitespace: {t!r}")
        if t in seen:
            raise InputError(f"{path}: duplicate team {t!r}")
        seen.add(t)
    return list(data)


def whole_number(text, what, where, minimum):
    if not WHOLE.fullmatch(text):
        raise InputError(f"{where}: {what} must be a whole number, got {text!r}")
    value = int(text)
    if value < minimum:
        raise InputError(f"{where}: {what} must be at least {minimum}, got {value}")
    return value


def parse_matches(path, teams):
    known = set(teams)
    matches = []
    played_in_round = {}  # (round, team) -> line
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            try:
                header = next(reader, None)
            except csv.Error as e:
                raise InputError(f"{path}: line 1: malformed CSV: {e}")
            if header != HEADER:
                raise InputError(
                    f"{path}: line 1: header must be {','.join(HEADER)}, got {header!r}"
                )
            while True:
                try:
                    row = next(reader)
                except StopIteration:
                    break
                except csv.Error as e:
                    raise InputError(f"{path}: line {reader.line_num}: malformed CSV: {e}")
                line = reader.line_num
                where = f"{path}: line {line}"
                if not row:
                    raise InputError(f"{where}: blank line")
                if len(row) != len(HEADER):
                    raise InputError(f"{where}: expected 5 columns, got {len(row)}")
                rnd_s, home, away, hg_s, ag_s = row
                rnd = whole_number(rnd_s, "round", where, 1)
                hg = whole_number(hg_s, "home_goals", where, 0)
                ag = whole_number(ag_s, "away_goals", where, 0)
                for role, name in (("home", home), ("away", away)):
                    if name not in known:
                        raise InputError(f"{where}: unknown {role} team {name!r}")
                if home == away:
                    raise InputError(f"{where}: team {home!r} plays itself")
                for name in (home, away):
                    prev = played_in_round.get((rnd, name))
                    if prev is not None:
                        raise InputError(
                            f"{where}: team {name!r} already plays in round {rnd} (line {prev})"
                        )
                    played_in_round[(rnd, name)] = line
                matches.append(Match(line, rnd, home, away, hg, ag))
    except OSError as e:
        raise InputError(f"{path}: cannot read: {e.strerror}")
    except UnicodeDecodeError as e:
        raise InputError(f"{path}: not valid UTF-8: {e}")
    return matches


def build_table(teams, matches):
    stats = {t: {"played": 0, "points": 0, "gd": 0} for t in teams}
    for m in matches:
        for team, scored, conceded in (
            (m.home, m.home_goals, m.away_goals),
            (m.away, m.away_goals, m.home_goals),
        ):
            s = stats[team]
            s["played"] += 1
            s["gd"] += scored - conceded
            s["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    rows = [
        {"team": t, "played": s["played"], "points": s["points"], "goal_difference": s["gd"]}
        for t, s in stats.items()
    ]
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
