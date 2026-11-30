"""League table: python3 table.py teams.json matches.csv

Prints one JSON array of standings. Any problem in the input files is
reported on stderr, all problems at once, and nothing is printed to stdout.
"""

import csv
import json
import sys
from dataclasses import dataclass

COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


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
        print(error, file=sys.stderr)
        return 1
    print(json.dumps([vars(s) for s in standings(teams, matches)]))
    return 0


# --- the table: plain values in, plain values out ---


def standings(teams, matches):
    """Every team in `teams`, best first: points, goal difference, then name."""
    rows = [_standing(team, matches) for team in teams]
    return sorted(rows, key=lambda s: (-s.points, -s.goal_difference, s.team))


def _standing(team, matches):
    played = points = goal_difference = 0
    for match in matches:
        if team == match.home:
            scored, conceded = match.home_goals, match.away_goals
        elif team == match.away:
            scored, conceded = match.away_goals, match.home_goals
        else:
            continue
        played += 1
        points += _points(scored, conceded)
        goal_difference += scored - conceded
    return Standing(team, played, points, goal_difference)


def _points(scored, conceded):
    if scored > conceded:
        return POINTS_FOR_WIN
    if scored == conceded:
        return POINTS_FOR_DRAW
    return 0


# --- the doors: files in, typed values or InputError out ---


def read_teams(path):
    with open(path, encoding="utf-8-sig") as file:
        try:
            names = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError([f"{path}: not valid JSON: {error}"])
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise InputError([f"{path}: must be a JSON list of team names"])

    problems = []
    seen = set()
    for name in names:
        if not name.strip():
            problems.append(f"{path}: blank team name")
        elif name != name.strip():
            problems.append(f"{path}: team name {name!r} has leading or trailing spaces")
        elif name in seen:
            problems.append(f"{path}: team {name!r} is listed more than once")
        seen.add(name)
    if problems:
        raise InputError(problems)
    return tuple(names)


def read_matches(path, teams):
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    if not rows or [c.strip() for c in rows[0]] != COLUMNS:
        raise InputError([f"{path}: first line must be the header {','.join(COLUMNS)}"])

    problems = []
    matches = []
    teams_seen_in_round = set()
    for line, cells in enumerate(rows[1:], start=2):
        if not cells:
            continue  # csv gives [] for an empty line
        where = f"{path} line {line}"
        try:
            match = _parse_match(cells, teams)
        except ValueError as error:
            problems.append(f"{where}: {error}")
            continue
        for team in (match.home, match.away):
            if (match.round, team) in teams_seen_in_round:
                problems.append(f"{where}: {team!r} already plays another match in round {match.round}")
            teams_seen_in_round.add((match.round, team))
        matches.append(match)
    if problems:
        raise InputError(problems)
    return tuple(matches)


def _parse_match(cells, teams):
    if len(cells) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} columns, found {len(cells)}")
    round_, home, away, home_goals, away_goals = (c.strip() for c in cells)
    match = Match(
        round=_whole_number(round_, "round"),
        home=home,
        away=away,
        home_goals=_whole_number(home_goals, "home_goals"),
        away_goals=_whole_number(away_goals, "away_goals"),
    )
    if match.round < 1:
        raise ValueError(f"round is {match.round}; it must be 1 or more")
    for team in (home, away):
        if team not in teams:
            raise ValueError(f"unknown team {team!r}; it is not in the teams file")
    if home == away:
        raise ValueError(f"{home!r} is both home and away")
    return match


def _whole_number(text, column):
    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"{column} is {text!r}; it must be a whole number, 0 or more")
    return int(text)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
