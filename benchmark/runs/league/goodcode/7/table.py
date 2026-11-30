"""League table: python3 table.py teams.json matches.csv

Prints one JSON array, one object per team, best team first.
Any problem in the input files stops the program with a message that names
the file and line; no row is skipped or repaired.
"""

import csv
import json
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    pass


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


def main(teams_path, matches_path):
    try:
        teams = read_teams(teams_path)
        matches = read_matches(matches_path, teams)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    table = build_table(teams, matches)
    print(json.dumps([vars(row) for row in table]))
    return 0


# --- Door: files in, typed values out ---------------------------------------


def read_teams(path):
    try:
        with open(path, encoding="utf-8-sig") as file:
            names = json.load(file)
    except (OSError, ValueError) as error:
        raise InputError(f"{path}: cannot read teams: {error}") from error
    return parse_teams(names, path)


def parse_teams(names, path):
    if not isinstance(names, list):
        raise InputError(f"{path}: expected a list of team names")
    seen = set()
    for name in names:
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{path}: team name {name!r} must be a non-blank string")
        if name != name.strip():
            raise InputError(f"{path}: team name {name!r} has spaces around it")
        if name in seen:
            raise InputError(f"{path}: team {name!r} is listed more than once")
        seen.add(name)
    return names


def read_matches(path, teams):
    try:
        # utf-8-sig: spreadsheet exports start with a byte-order mark that
        # would otherwise stick to the first column name.
        with open(path, encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
    except (OSError, ValueError) as error:
        raise InputError(f"{path}: cannot read matches: {error}") from error
    if not rows:
        raise InputError(f"{path}: file is empty, expected a header row")
    header = [cell.strip() for cell in rows[0]]
    if header != MATCH_COLUMNS:
        raise InputError(f"{path}: line 1: header is {header}, expected {MATCH_COLUMNS}")

    matches = []
    teams_seen_in_round = set()
    for line, row in enumerate(rows[1:], start=2):
        where = f"{path}: line {line}"
        match = parse_match(row, set(teams), where)
        for team in (match.home, match.away):
            if (match.round, team) in teams_seen_in_round:
                raise InputError(
                    f"{where}: {team!r} already plays another match in round {match.round}"
                )
            teams_seen_in_round.add((match.round, team))
        matches.append(match)
    return matches


def parse_match(row, teams, where):
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} columns, got {len(row)}: {row}")
    round_text, home, away, home_goals_text, away_goals_text = (cell.strip() for cell in row)
    round_number = parse_whole_number(round_text, "round", where)
    if round_number < 1:
        raise InputError(f"{where}: round is {round_number}, must be 1 or more")
    for role, team in (("home", home), ("away", away)):
        if team not in teams:
            raise InputError(f"{where}: {role} team {team!r} is not in the teams file")
    if home == away:
        raise InputError(f"{where}: {home!r} cannot play itself")
    return Match(
        round=round_number,
        home=home,
        away=away,
        home_goals=parse_whole_number(home_goals_text, "home_goals", where),
        away_goals=parse_whole_number(away_goals_text, "away_goals", where),
    )


def parse_whole_number(text, column, where):
    if not (text.isascii() and text.isdigit()):
        raise InputError(f"{where}: {column} is {text!r}, must be a whole number, 0 or more")
    return int(text)


# --- Core: values in, values out --------------------------------------------


def build_table(teams, matches):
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
        points += points_for(scored, conceded)
    return Standing(team, played, points, goal_difference)


def points_for(scored, conceded):
    if scored > conceded:
        return POINTS_FOR_WIN
    if scored == conceded:
        return POINTS_FOR_DRAW
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
