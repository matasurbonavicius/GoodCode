"""Print the league table for a list of teams and their match results.

Usage: python3 table.py teams.json matches.csv
"""

import csv
import json
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    """The input files are not a valid league. The message says what to fix."""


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


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: python3 table.py teams.json matches.csv")
    teams_path, matches_path = argv[1], argv[2]
    try:
        teams = read_teams(teams_path)
        matches = read_matches(matches_path, teams)
    except InputError as error:
        sys.exit(f"error: {error}")
    print(render(build_table(teams, matches)))


# --- Door: files in, typed values out ---------------------------------------


def read_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as file:
            raw = json.load(file)
    except (OSError, ValueError) as error:
        raise InputError(f"cannot read {path}: {error}") from error
    return parse_teams(raw, path)


def parse_teams(raw, source):
    if not isinstance(raw, list):
        raise InputError(f"{source}: expected a list of team names")
    teams = []
    for position, name in enumerate(raw, start=1):
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{source}: entry {position} is {name!r}, expected a team name")
        if name != name.strip():
            raise InputError(f"{source}: team {name!r} has spaces around it")
        if name in teams:
            raise InputError(f"{source}: team {name!r} is listed more than once")
        teams.append(name)
    return teams


def read_matches(path, teams):
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError(f"cannot read {path}: {error}") from error
    return parse_matches(rows, teams, path)


def parse_matches(rows, teams, source):
    if not rows or [cell.strip() for cell in rows[0]] != MATCH_COLUMNS:
        raise InputError(f"{source}: line 1 must be the header {','.join(MATCH_COLUMNS)}")
    matches = []
    busy = set()  # (round, team) pairs already used
    for line, row in enumerate(rows[1:], start=2):
        if not row:
            continue  # a blank line holds no match
        where = f"{source} line {line}"
        match = parse_match(row, teams, where)
        for team in (match.home, match.away):
            if (match.round, team) in busy:
                raise InputError(f"{where}: {team} already plays in round {match.round}")
            busy.add((match.round, team))
        matches.append(match)
    return matches


def parse_match(row, teams, where):
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} columns, found {len(row)}")
    round_text, home, away, home_goals_text, away_goals_text = (cell.strip() for cell in row)
    for team in (home, away):
        if team not in teams:
            raise InputError(f"{where}: unknown team {team!r}; it is not in the teams file")
    if home == away:
        raise InputError(f"{where}: {home} cannot play itself")
    return Match(
        round=parse_whole_number(round_text, "round", minimum=1, where=where),
        home=home,
        away=away,
        home_goals=parse_whole_number(home_goals_text, "home_goals", minimum=0, where=where),
        away_goals=parse_whole_number(away_goals_text, "away_goals", minimum=0, where=where),
    )


def parse_whole_number(text, column, minimum, where):
    if not (text.isascii() and text.isdigit()):
        raise InputError(f"{where}: {column} is {text!r}, expected a whole number")
    number = int(text)
    if number < minimum:
        raise InputError(f"{where}: {column} is {number}, must be at least {minimum}")
    return number


# --- Logic: values in, values out --------------------------------------------


def build_table(teams, matches):
    """Standings for every team, best first."""
    standings = [standing_of(team, matches) for team in teams]
    return sorted(standings, key=lambda s: (-s.points, -s.goal_difference, s.team))


def standing_of(team, matches):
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
        if scored > conceded:
            points += POINTS_FOR_WIN
        elif scored == conceded:
            points += POINTS_FOR_DRAW
    return Standing(team, played, points, goal_difference)


# --- Output ------------------------------------------------------------------


def render(table):
    return json.dumps(
        [
            {
                "team": s.team,
                "played": s.played,
                "points": s.points,
                "goal_difference": s.goal_difference,
            }
            for s in table
        ]
    )


if __name__ == "__main__":
    main(sys.argv)
