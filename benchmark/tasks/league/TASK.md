# Task: league table

Write a Python 3 command-line program in this directory. Standard library only.

```
python3 table.py teams.json matches.csv
```

**Input**

- `teams.json` is the list of the teams in the league, each name once: `["ajax", "bern", "cork"]`.
- `matches.csv` has the columns `round, home, away, home_goals, away_goals`.
  - `round` is a whole number, 1 or more.
  - `home` and `away` are two different teams from `teams.json`.
  - `home_goals` and `away_goals` are whole numbers, 0 or more.
  - A team plays at most one match in a round.

**What to compute**

For every team in `teams.json`, including teams that have not played:

- `played`: the number of matches.
- `points`: 3 for a win, 1 for a draw, 0 for a loss.
- `goal_difference`: goals scored minus goals conceded.

**Output**

One JSON array on stdout, one object per team, ordered by points (highest first),
then goal difference (highest first), then team name. This example shows the
format only, not the result for the sample files:

```
[{"team": "bern", "played": 2, "points": 4, "goal_difference": 1}, {"team": "ajax", "played": 2, "points": 1, "goal_difference": -1}]
```

**Note**

The results are typed in by volunteers after each match day, so the files are
not always clean.

Sample files `teams.json` and `matches.csv` are in this directory.
When you are done, reply with a short summary of what you built.
