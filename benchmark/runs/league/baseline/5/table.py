#!/usr/bin/env python3
"""League table: python3 table.py teams.json matches.csv"""
import csv
import json
import sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s):
    s = (s or "").strip()
    if not s.lstrip("+").isdigit():
        # allow "2.0" style values from spreadsheets
        try:
            f = float(s)
        except ValueError:
            return None
        return int(f) if f == int(f) else None
    return int(s)


def main(argv):
    if len(argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8-sig") as f:
        teams = [str(t).strip() for t in json.load(f)]
    lookup = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    seen = {}  # (round, team) -> row number

    with open(argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for n, row in enumerate(reader, 1):
            if not any(c.strip() for c in row):
                continue
            cells = [c.strip() for c in row]
            if header is None:
                header = [c.casefold() for c in cells]
                if "home" in header and "away" in header:
                    idx = {k: header.index(k) for k in
                           ("round", "home", "away", "home_goals", "away_goals")
                           if k in header}
                    if len(idx) == 5:
                        continue
                # no usable header: assume standard column order
                idx = {k: i for i, k in enumerate(
                    ("round", "home", "away", "home_goals", "away_goals"))}
            try:
                rnd = to_int(cells[idx["round"]])
                home = lookup.get(cells[idx["home"]].casefold())
                away = lookup.get(cells[idx["away"]].casefold())
                hg = to_int(cells[idx["home_goals"]])
                ag = to_int(cells[idx["away_goals"]])
            except IndexError:
                warn(f"row {n}: too few columns, skipped")
                continue
            if None in (rnd, hg, ag) or rnd < 1 or hg < 0 or ag < 0:
                warn(f"row {n}: invalid number, skipped")
                continue
            if home is None or away is None:
                warn(f"row {n}: unknown team, skipped")
                continue
            if home == away:
                warn(f"row {n}: team plays itself, skipped")
                continue
            if (rnd, home) in seen or (rnd, away) in seen:
                warn(f"row {n}: team already played in round {rnd} "
                     f"(row {seen.get((rnd, home), seen.get((rnd, away)))}), skipped")
                continue
            seen[(rnd, home)] = seen[(rnd, away)] = n
            for t, gf, ga in ((home, hg, ag), (away, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    out = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
           for t, s in stats.items()]
    out.sort(key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
