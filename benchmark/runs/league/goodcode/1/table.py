"""Prints a league table as JSON from a list of teams and a CSV of match results.

Usage: python3 table.py teams.json matches.csv

Bad input is rejected whole: every problem found is listed on stderr, nothing is
printed on stdout, and the exit code is 1.
"""

import csv
import json
import re
import sys
from collections import namedtuple

Match = namedtuple("Match", "round home away home_goals away_goals")

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
WHOLE_NUMBER = re.compile(r"[0-9]+")

POINTS_FOR_WIN = 3
POINTS_FOR_DRAW = 1


class InputError(Exception):
    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


def main(teams_path, matches_path):
    teams = read_teams(teams_path)
    matches = read_matches(matches_path, teams)
    print(json.dumps(build_table(teams, matches)))


def build_table(teams, matches):
    rows = [standing(team, matches) for team in teams]
    return sorted(rows, key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))


def standing(team, matches):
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
    return {
        "team": team,
        "played": played,
        "points": points,
        "goal_difference": goal_difference,
    }


def points_for(scored, conceded):
    if scored > conceded:
        return POINTS_FOR_WIN
    if scored == conceded:
        return POINTS_FOR_DRAW
    return 0


def read_teams(path):
    with open(path, encoding="utf-8") as file:
        try:
            teams = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError([f"{path}: not valid JSON: {error}"])
    return parse_teams(teams, path)


def parse_teams(teams, path):
    if not isinstance(teams, list):
        raise InputError([f"{path}: expected a list of team names, got {teams!r}"])
    problems = []
    seen = set()
    for index, team in enumerate(teams, start=1):
        if not isinstance(team, str) or not team.strip():
            problems.append(f"{path}: entry {index} is {team!r}; expected a non-blank team name")
        elif team in seen:
            problems.append(f"{path}: team {team!r} is listed more than once")
        seen.add(team)
    if problems:
        raise InputError(problems)
    return teams


def read_matches(path, teams):
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        if header != MATCH_COLUMNS:
            raise InputError([f"{path}: header is {header!r}; expected {MATCH_COLUMNS!r}"])
        numbered_rows = [(reader.line_num, row) for row in reader]
    return parse_matches(numbered_rows, set(teams), path)


def parse_matches(numbered_rows, teams, path):
    problems = []
    matches = []
    for line, row in numbered_rows:
        if not row:
            continue  # a blank line carries no match
        row_problems = row_problems_for(row, teams)
        problems += [f"{path} line {line}: {problem}" for problem in row_problems]
        if not row_problems:
            matches.append(Match(int(row[0]), row[1], row[2], int(row[3]), int(row[4])))
    problems += double_bookings(matches, path)
    if problems:
        raise InputError(problems)
    return matches


def row_problems_for(row, teams):
    if len(row) != len(MATCH_COLUMNS):
        return [f"expected {len(MATCH_COLUMNS)} columns, got {len(row)}: {row!r}"]
    problems = []
    round_, home, away, home_goals, away_goals = row
    if not WHOLE_NUMBER.fullmatch(round_) or int(round_) < 1:
        problems.append(f"round is {round_!r}; expected a whole number, 1 or more")
    for column, goals in (("home_goals", home_goals), ("away_goals", away_goals)):
        if not WHOLE_NUMBER.fullmatch(goals):
            problems.append(f"{column} is {goals!r}; expected a whole number, 0 or more")
    for column, team in (("home", home), ("away", away)):
        if team not in teams:
            problems.append(f"{column} team {team!r} is not in the teams file")
    if home == away:
        problems.append(f"{home!r} plays itself")
    return problems


def double_bookings(matches, path):
    """Reports each team that appears twice in one round (this also catches repeated rows)."""
    seen = set()
    problems = []
    for match in matches:
        for team in (match.home, match.away):
            if (match.round, team) in seen:
                problems.append(f"{path}: {team!r} plays more than once in round {match.round}")
            seen.add((match.round, team))
    return problems


def run(argv):
    if len(argv) != 3:
        print("usage: python3 table.py teams.json matches.csv", file=sys.stderr)
        return 2
    try:
        main(argv[1], argv[2])
    except InputError as error:
        for problem in error.problems:
            print(problem, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"cannot read {error.filename}: {error.strerror}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv))
