"""League table: python3 table.py teams.json matches.csv

Prints one JSON array, one object per team, best team first.
Any problem in the input files stops the run with a message naming the file,
the line and the value, and exit code 1. No row is skipped or corrected.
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


def main(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    teams_path, matches_path = argv[1], argv[2]
    try:
        teams = read_teams(teams_path)
        matches = read_matches(matches_path, teams)
    except (InputError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps([standing_to_json(s) for s in league_table(teams, matches)]))
    return 0


def standing_to_json(standing):
    return {
        "team": standing.team,
        "played": standing.played,
        "points": standing.points,
        "goal_difference": standing.goal_difference,
    }


# --- Decide: standings from parsed values ---------------------------------


def league_table(teams, matches):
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
        points += points_for(scored, conceded)
        goal_difference += scored - conceded
    return Standing(team, played, points, goal_difference)


def points_for(scored, conceded):
    if scored > conceded:
        return POINTS_FOR_WIN
    if scored == conceded:
        return POINTS_FOR_DRAW
    return 0


# --- Doors: parse the two input files -------------------------------------


def read_teams(path):
    with open(path, encoding="utf-8-sig") as file:
        try:
            teams = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error
    return parse_teams(teams, path)


def parse_teams(teams, path):
    if not isinstance(teams, list):
        raise InputError(f"{path}: expected a list of team names, got {teams!r}")
    seen = set()
    for team in teams:
        if not isinstance(team, str) or not team.strip():
            raise InputError(f"{path}: team name must be a non-blank string, got {team!r}")
        if team in seen:
            raise InputError(f"{path}: team {team!r} is listed more than once")
        seen.add(team)
    return teams


def read_matches(path, teams):
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    if not rows or rows[0] != MATCH_COLUMNS:
        raise InputError(f"{path}: line 1: header must be {','.join(MATCH_COLUMNS)}")
    matches = []
    teams_seen_in_round = set()
    for line, row in enumerate(rows[1:], start=2):
        if not row:
            continue  # csv.reader yields [] for a blank line
        match = parse_match(row, teams, f"{path}: line {line}")
        for team in (match.home, match.away):
            if (match.round, team) in teams_seen_in_round:
                raise InputError(
                    f"{path}: line {line}: {team!r} already plays in round {match.round}"
                )
            teams_seen_in_round.add((match.round, team))
        matches.append(match)
    return matches


def parse_match(row, teams, where):
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} columns, got {len(row)}: {row!r}")
    round_text, home, away, home_goals_text, away_goals_text = row
    round_number = parse_whole_number(round_text, "round", where)
    if round_number < 1:
        raise InputError(f"{where}: round must be 1 or more, got {round_text!r}")
    for team in (home, away):
        if team not in teams:
            raise InputError(f"{where}: team {team!r} is not in the teams file")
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
    # isascii: int() would also accept unicode digits, signs and underscores
    if not (text.isascii() and text.isdigit()):
        raise InputError(f"{where}: {column} must be a whole number, 0 or more, got {text!r}")
    return int(text)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
