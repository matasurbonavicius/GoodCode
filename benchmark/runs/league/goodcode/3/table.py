"""League table: python3 table.py teams.json matches.csv

Prints one JSON array, best team first. Any bad input stops the run with a
message naming the file and line, so a typo never turns into a wrong table.
"""

import csv
import json
import sys
from dataclasses import dataclass

MATCH_COLUMNS = ["round", "home", "away", "home_goals", "away_goals"]
POINTS_WIN = 3
POINTS_DRAW = 1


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
        sys.exit("usage: python3 table.py teams.json matches.csv")
    try:
        teams = read_teams(argv[1])
        matches = read_matches(argv[2], teams)
    except InputError as error:
        sys.exit(f"error: {error}")
    print(json.dumps(render(league_table(teams, matches))))


# --- Doors: raw files in, typed values out -------------------------------


def read_teams(path):
    with open(path, encoding="utf-8-sig") as file:
        try:
            names = json.load(file)
        except json.JSONDecodeError as error:
            raise InputError(f"{path}: not valid JSON: {error}") from error
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise InputError(f'{path}: must be a list of team names, like ["ajax", "bern"]')
    seen = set()
    for name in names:
        if not name.strip():
            raise InputError(f"{path}: blank team name")
        if name in seen:
            raise InputError(f"{path}: team {name!r} is listed twice")
        seen.add(name)
    return names


def read_matches(path, teams):
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = [column.strip() for column in next(reader, [])]
        if header != MATCH_COLUMNS:
            raise InputError(f"{path}: header must be {','.join(MATCH_COLUMNS)}, got {','.join(header)!r}")
        matches = []
        for row in reader:
            if not row:
                continue
            matches.append(parse_match(row, f"{path} line {reader.line_num}", set(teams)))
    check_one_match_per_round(matches, path)
    return matches


def parse_match(row, where, teams):
    if len(row) != len(MATCH_COLUMNS):
        raise InputError(f"{where}: expected {len(MATCH_COLUMNS)} fields, got {len(row)}: {row}")
    round_text, home, away, home_goals_text, away_goals_text = (field.strip() for field in row)
    for name in (home, away):
        if name not in teams:
            raise InputError(f"{where}: unknown team {name!r}; it is not in the teams file")
    if home == away:
        raise InputError(f"{where}: {home!r} cannot play itself")
    return Match(
        round=parse_whole_number(round_text, "round", minimum=1, where=where),
        home=home,
        away=away,
        home_goals=parse_whole_number(home_goals_text, "home_goals", minimum=0, where=where),
        away_goals=parse_whole_number(away_goals_text, "away_goals", minimum=0, where=where),
    )


def parse_whole_number(text, column, minimum, where):
    # isdecimal rejects "-1", "2.5", "1e3" and "" without int()'s leniency
    # ("1_000", " 7"); isascii keeps out non-Western digits.
    if not (text.isascii() and text.isdecimal()):
        raise InputError(f"{where}: {column} must be a whole number, got {text!r}")
    number = int(text)
    if number < minimum:
        raise InputError(f"{where}: {column} must be {minimum} or more, got {number}")
    return number


def check_one_match_per_round(matches, path):
    played_in = set()
    for match in matches:
        for team in (match.home, match.away):
            if (match.round, team) in played_in:
                raise InputError(f"{path}: {team!r} plays more than once in round {match.round}")
            played_in.add((match.round, team))


# --- Logic: values in, values out ----------------------------------------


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
        return POINTS_WIN
    if scored == conceded:
        return POINTS_DRAW
    return 0


def render(standings):
    return [
        {
            "team": s.team,
            "played": s.played,
            "points": s.points,
            "goal_difference": s.goal_difference,
        }
        for s in standings
    ]


if __name__ == "__main__":
    main(sys.argv)
