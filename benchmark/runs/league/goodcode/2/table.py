"""Print a league table as JSON from a list of teams and a CSV of match results.

Usage: python3 table.py teams.json matches.csv
"""

import csv
import json
import re
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
WIN_POINTS = 3
DRAW_POINTS = 1


class InputError(Exception):
    """The input files are not a valid league; the message says what to fix."""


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
    except OSError as error:
        print(f"error: cannot read {error.filename}: {error.strerror}", file=sys.stderr)
        return 1
    table = build_table(teams, matches)
    print(json.dumps([standing_to_json(standing) for standing in table]))
    return 0


def build_table(teams: list[str], matches: list[Match]) -> list[Standing]:
    standings = [standing_of(team, matches) for team in teams]
    return sorted(standings, key=lambda s: (-s.points, -s.goal_difference, s.team))


def standing_of(team: str, matches: list[Match]) -> Standing:
    played = 0
    points = 0
    goal_difference = 0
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


def points_for(scored: int, conceded: int) -> int:
    if scored > conceded:
        return WIN_POINTS
    if scored == conceded:
        return DRAW_POINTS
    return 0


def standing_to_json(standing: Standing) -> dict:
    return {
        "team": standing.team,
        "played": standing.played,
        "points": standing.points,
        "goal_difference": standing.goal_difference,
    }


# --- Doors: everything below turns file contents into typed values or raises InputError.


def read_teams(path: str) -> list[str]:
    with open(path, encoding="utf-8") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(raw, list):
        raise InputError(f"{path} must be a JSON list of team names")
    problems = []
    seen = set()
    for index, name in enumerate(raw, start=1):
        if not isinstance(name, str) or not name.strip():
            problems.append(f"{path} entry {index}: {name!r} is not a team name")
        elif name in seen:
            problems.append(f"{path} entry {index}: team {name!r} is listed twice")
        seen.add(name)
    raise_if_any(problems)
    return raw


def read_matches(path: str, teams: list[str]) -> list[Match]:
    # utf-8-sig: spreadsheet exports put an invisible marker before the first header.
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        if header != MATCH_COLUMNS:
            raise InputError(
                f"{path} line 1: columns must be {','.join(MATCH_COLUMNS)}, found {header}"
            )
        problems = []
        matches = []
        for line, row in enumerate(reader, start=2):
            if not row:
                continue
            try:
                matches.append(parse_match(row, set(teams)))
            except InputError as error:
                problems.append(f"{path} line {line}: {error}")
    problems += find_double_bookings(matches, path)
    raise_if_any(problems)
    return matches


def parse_match(row: list[str], teams: set[str]) -> Match:
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"expected {len(MATCH_COLUMNS)} fields, found {len(row)}: {row}")
    round_text, home, away, home_goals_text, away_goals_text = row
    round_number = parse_whole_number(round_text, "round")
    if round_number < 1:
        raise InputError(f"round is {round_number}; it must be 1 or more")
    for team in (home, away):
        if team not in teams:
            raise InputError(f"team {team!r} is not in the teams file")
    if home == away:
        raise InputError(f"{home!r} is both home and away")
    return Match(
        round=round_number,
        home=home,
        away=away,
        home_goals=parse_whole_number(home_goals_text, "home_goals"),
        away_goals=parse_whole_number(away_goals_text, "away_goals"),
    )


def parse_whole_number(text: str, column: str) -> int:
    # Plain ASCII digits only: int() would also accept "+3", " 3", "1_0" and non-ASCII digits.
    if not re.fullmatch(r"[0-9]+", text):
        raise InputError(f"{column} is {text!r}; it must be a whole number, 0 or more")
    return int(text)


def find_double_bookings(matches: list[Match], path: str) -> list[str]:
    seen = set()
    problems = []
    for match in matches:
        for team in (match.home, match.away):
            if (match.round, team) in seen:
                problems.append(f"{path}: {team!r} plays more than once in round {match.round}")
            seen.add((match.round, team))
    return problems


def raise_if_any(problems: list[str]) -> None:
    if problems:
        raise InputError("\n".join(problems))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
