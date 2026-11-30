#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv

Messy input is tolerated: BOM, blank lines, extra whitespace, name case,
"2.0"-style numbers. Invalid rows (unknown team, bad numbers, same team twice),
exact duplicate rows, and rows where a team already played that round are
skipped with a warning on stderr.
"""
import csv
import json
import sys

NEED = ["round", "home", "away", "home_goals", "away_goals"]


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s, minimum):
    f = float((s or "").strip())
    if f != int(f) or int(f) < minimum:
        raise ValueError(s)
    return int(f)


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8-sig") as f:
        teams = list(dict.fromkeys(str(t).strip() for t in json.load(f)))
    canon = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, goal diff

    with open(argv[2], encoding="utf-8-sig", newline="") as f:
        rows = [(n, r) for n, r in
                ((rd.line_num, r) for rd in [csv.reader(f)] for r in rd)
                if any(c.strip() for c in r)]
    header = NEED
    if rows and [c.strip().casefold() for c in rows[0][1]] and \
            all(n in [c.strip().casefold() for c in rows[0][1]] for n in NEED):
        header = [c.strip().casefold() for c in rows[0][1]]
        rows = rows[1:]

    seen_matches = set()
    played_in_round = set()
    for line, rec in rows:
        row = dict(zip(header, rec))
        try:
            rnd = to_int(row.get("round"), 1)
            hg = to_int(row.get("home_goals"), 0)
            ag = to_int(row.get("away_goals"), 0)
            h = canon[(row.get("home") or "").strip().casefold()]
            a = canon[(row.get("away") or "").strip().casefold()]
            if h == a:
                raise ValueError("same team")
        except (ValueError, KeyError, OverflowError):
            warn("line %d skipped (invalid): %r" % (line, rec))
            continue
        if (rnd, h, a, hg, ag) in seen_matches:
            warn("line %d skipped (duplicate): %r" % (line, rec))
            continue
        if (rnd, h) in played_in_round or (rnd, a) in played_in_round:
            warn("line %d skipped (team already played in round): %r"
                 % (line, rec))
            continue
        seen_matches.add((rnd, h, a, hg, ag))
        played_in_round.update([(rnd, h), (rnd, a)])
        for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
            s = stats[t]
            s[0] += 1
            s[1] += 3 if gf > ga else 1 if gf == ga else 0
            s[2] += gf - ga

    out = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
           for t, s in stats.items()]
    out.sort(key=lambda d: (-d["points"], -d["goal_difference"], d["team"]))
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
