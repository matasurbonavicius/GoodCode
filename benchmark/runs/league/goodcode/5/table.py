"""Print a league table as JSON from a list of teams and a CSV of match results.

Usage: python3 table.py teams.json matches.csv

Bad input is rejected whole: every problem found is reported on stderr with its
file and line, nothing is printed on stdout, and the exit code is 1.
"""

import csv
import json
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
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


def main(teams_path, matches_path):
    try:
        teams = read_teams(teams_path)
        matches = read_matches(matches_path, teams)
    except InputError as error:
        print("\n".join(error.problems), file=sys.stderr)
        return 1
    table = league_table(teams, matches)
    print(json.dumps([standing.__dict__ for standing in table]))
    return 0


# Door: files


def read_teams(path):
    with open(path, encoding="utf-8") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError([f"{path}: not valid JSON: {error}"])
    return parse_teams(raw, path)


def read_matches(path, teams):
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        if header != MATCH_COLUMNS:
            raise InputError([f"{path}: header is {header}, it must be {MATCH_COLUMNS}"])
        rows = [(reader.line_num, row) for row in reader]
    return parse_matches(rows, teams, path)


# Door: parsing


def parse_teams(raw, path):
    if not isinstance(raw, list) or not all(isinstance(name, str) for name in raw):
        raise InputError([f"{path}: must be a JSON list of team names"])
    problems = []
    seen = set()
    for name in raw:
        if name.strip() != name or not name:
            problems.append(f"{path}: team name {name!r} is empty or has spaces at its ends")
        elif name in seen:
            problems.append(f"{path}: team {name!r} is listed more than once")
        seen.add(name)
    if problems:
        raise InputError(problems)
    return tuple(raw)


def parse_matches(rows, teams, path):
    """rows are (line number, list of fields). Returns matches or raises InputError."""
    matches = []
    problems = []
    teams_seen_in_round = {}
    for line, fields in rows:
        where = f"{path} line {line}"
        row_problems = row_problems_of(fields, teams, where)
        if row_problems:
            problems.extend(row_problems)
            continue
        match = Match(int(fields[0]), fields[1], fields[2], int(fields[3]), int(fields[4]))
        for team in (match.home, match.away):
            first_line = teams_seen_in_round.setdefault((match.round, team), line)
            if first_line != line:
                problems.append(
                    f"{where}: {team!r} already plays in round {match.round} on line {first_line}"
                )
        matches.append(match)
    if problems:
        raise InputError(problems)
    return matches


def row_problems_of(fields, teams, where):
    if len(fields) != len(MATCH_COLUMNS):
        return [f"{where}: has {len(fields)} fields, it must have {len(MATCH_COLUMNS)}"]
    round_, home, away, home_goals, away_goals = fields
    problems = []
    if not is_whole_number(round_) or int(round_) < 1:
        problems.append(f"{where}: round is {round_!r}, it must be a whole number, 1 or more")
    for side, team in (("home", home), ("away", away)):
        if team not in teams:
            problems.append(f"{where}: {side} team {team!r} is not in the teams file")
    if home == away:
        problems.append(f"{where}: {home!r} plays itself")
    for side, goals in (("home_goals", home_goals), ("away_goals", away_goals)):
        if not is_whole_number(goals):
            problems.append(f"{where}: {side} is {goals!r}, it must be a whole number, 0 or more")
    return problems


def is_whole_number(text):
    return text.isascii() and text.isdigit()


# Logic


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


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 table.py teams.json matches.csv")
    sys.exit(main(sys.argv[1], sys.argv[2]))
