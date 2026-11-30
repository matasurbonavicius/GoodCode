"""Print a league table as JSON from a list of teams and a CSV of match results.

Usage: python3 table.py teams.json matches.csv

Any unclean input stops the run with a message naming the file, line and value,
and exit status 1. Nothing is skipped or corrected, because a dropped match
would silently give a wrong table.
"""

import csv
import json
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    """An input file does not hold what the task says it holds."""


@dataclass(frozen=True)
class Match:
    round: int
    home: str
    away: str
    home_goals: int
    away_goals: int


@dataclass(frozen=True)
class Standing:
    team: str
    played: int
    points: int
    goal_difference: int


def main(teams_path: str, matches_path: str) -> None:
    teams = read_teams(teams_path)
    matches = read_matches(matches_path, teams)
    standings = build_table(teams, matches)
    print(json.dumps([vars(standing) for standing in standings]))


# --- Door: parse the files ---------------------------------------------------


def read_teams(path: str) -> list[str]:
    with open(path, encoding="utf-8-sig") as file:
        try:
            names = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error

    if not isinstance(names, list):
        raise InputError(f"{path}: expected a list of team names, got {names!r}")

    teams = []
    for name in names:
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{path}: team name must be a non-blank string, got {name!r}")
        team = name.strip()
        if team in teams:
            raise InputError(f"{path}: team {team!r} is listed more than once")
        teams.append(team)
    return teams


def read_matches(path: str, teams: list[str]) -> list[Match]:
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        if header is None or [column.strip() for column in header] != MATCH_COLUMNS:
            raise InputError(f"{path}: line 1: header must be {','.join(MATCH_COLUMNS)}, got {header!r}")

        matches = []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            where = f"{path}: line {reader.line_num}"
            matches.append(parse_match(row, teams, where))

    reject_repeat_in_round(matches, path)
    return matches


def parse_match(row: list[str], teams: list[str], where: str) -> Match:
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} columns, got {len(row)}: {row!r}")
    round_text, home_text, away_text, home_goals_text, away_goals_text = (cell.strip() for cell in row)

    match = Match(
        round=parse_whole_number(round_text, "round", where),
        home=home_text,
        away=away_text,
        home_goals=parse_whole_number(home_goals_text, "home_goals", where),
        away_goals=parse_whole_number(away_goals_text, "away_goals", where),
    )
    if match.round < 1:
        raise InputError(f"{where}: round must be 1 or more, got {match.round}")
    for team in (match.home, match.away):
        if team not in teams:
            raise InputError(f"{where}: team {team!r} is not in the teams file")
    if match.home == match.away:
        raise InputError(f"{where}: {match.home!r} cannot play itself")
    return match


def parse_whole_number(text: str, column: str, where: str) -> int:
    if not (text.isascii() and text.isdigit()):
        raise InputError(f"{where}: {column} must be a whole number, got {text!r}")
    return int(text)


def reject_repeat_in_round(matches: list[Match], path: str) -> None:
    seen = set()
    for match in matches:
        for team in (match.home, match.away):
            if (match.round, team) in seen:
                raise InputError(f"{path}: {team!r} plays more than once in round {match.round}")
            seen.add((match.round, team))


# --- Decide: compute the table -----------------------------------------------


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


# --- Heart: command line -----------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 table.py teams.json matches.csv")
    try:
        main(sys.argv[1], sys.argv[2])
    except (InputError, OSError) as error:
        sys.exit(f"error: {error}")
