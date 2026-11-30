"""Prints a league table as JSON from a team list and a match results file.

Usage: python3 table.py teams.json matches.csv

Input that makes no sense is rejected with a message naming the file, line and
value; nothing is skipped or corrected, because a silently dropped match gives a
wrong table.
"""

import csv
import json
import re
import sys
from typing import NamedTuple

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
WHOLE_NUMBER = re.compile(r"[0-9]+")
POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    """The input files are not usable; the message says what to fix."""


class Match(NamedTuple):
    round: int
    home: str
    away: str
    home_goals: int
    away_goals: int


class Standing(NamedTuple):
    team: str
    played: int
    points: int
    goal_difference: int


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    teams_path, matches_path = argv[1], argv[2]
    try:
        teams = read_teams(teams_path)
        matches = read_matches(matches_path, teams)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    table = build_table(teams, matches)
    print(json.dumps([standing._asdict() for standing in table]))
    return 0


# Door: teams.json

def read_teams(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8-sig") as file:
            names = json.load(file)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error.strerror}") from error
    except ValueError as error:
        raise InputError(f"{path} is not valid JSON: {error}") from error
    return parse_teams(names, path)


def parse_teams(names: object, path: str) -> list[str]:
    if not isinstance(names, list):
        raise InputError(f'{path} must be a JSON list of team names, like ["ajax", "bern"]')
    teams: list[str] = []
    for name in names:
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{path} has {name!r} in the team list; every team must be a non-blank string")
        team = name.strip()
        if team in teams:
            raise InputError(f"{path} lists team {team!r} more than once")
        teams.append(team)
    return teams


# Door: matches.csv

def read_matches(path: str, teams: list[str]) -> list[Match]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
    except OSError as error:
        raise InputError(f"cannot read {path}: {error.strerror}") from error
    except (csv.Error, UnicodeDecodeError) as error:
        raise InputError(f"{path} is not readable CSV: {error}") from error
    return parse_matches(rows, path, teams)


def parse_matches(rows: list[list[str]], path: str, teams: list[str]) -> list[Match]:
    if not rows or [cell.strip() for cell in rows[0]] != MATCH_COLUMNS:
        raise InputError(f"{path} line 1 must be the header {','.join(MATCH_COLUMNS)}")
    matches: list[Match] = []
    rounds_played: set[tuple[int, str]] = set()
    for line, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        match = parse_match(row, f"{path} line {line}", teams)
        for team in (match.home, match.away):
            if (match.round, team) in rounds_played:
                raise InputError(f"{path} line {line}: {team!r} already plays in round {match.round}")
            rounds_played.add((match.round, team))
        matches.append(match)
    return matches


def parse_match(row: list[str], where: str, teams: list[str]) -> Match:
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} columns, found {len(row)}: {row}")
    round_text, home, away, home_goals_text, away_goals_text = (cell.strip() for cell in row)
    round_number = parse_whole_number(round_text, "round", where)
    if round_number < 1:
        raise InputError(f"{where}: round is {round_number}; it must be 1 or more")
    for team in (home, away):
        if team not in teams:
            raise InputError(f"{where}: team {team!r} is not in the team list")
    if home == away:
        raise InputError(f"{where}: {home!r} is both home and away")
    return Match(
        round=round_number,
        home=home,
        away=away,
        home_goals=parse_whole_number(home_goals_text, "home_goals", where),
        away_goals=parse_whole_number(away_goals_text, "away_goals", where),
    )


def parse_whole_number(text: str, column: str, where: str) -> int:
    if not WHOLE_NUMBER.fullmatch(text):
        raise InputError(f"{where}: {column} is {text!r}; it must be a whole number, 0 or more")
    return int(text)


# Logic

def build_table(teams: list[str], matches: list[Match]) -> list[Standing]:
    standings = [standing_of(team, matches) for team in teams]
    return sorted(standings, key=lambda s: (-s.points, -s.goal_difference, s.team))


def standing_of(team: str, matches: list[Match]) -> Standing:
    played = points = goal_difference = 0
    for match in matches:
        if team == match.home:
            scored, conceded = match.home_goals, match.away_goals
        elif team == match.away:
            scored, conceded = match.away_goals, match.home_goals
        else:
            continue
        played += 1
        goal_difference += scored - conceded
        points += points_for(scored, conceded)
    return Standing(team, played, points, goal_difference)


def points_for(scored: int, conceded: int) -> int:
    if scored > conceded:
        return POINTS_FOR_WIN
    if scored == conceded:
        return POINTS_FOR_DRAW
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
