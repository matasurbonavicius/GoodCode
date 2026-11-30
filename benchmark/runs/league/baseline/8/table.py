#!/usr/bin/env python3
import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = int(s)
    except ValueError:
        try:
            f = float(s)
        except ValueError:
            return None
        if f != int(f):
            return None
        v = int(f)
    return v


def main():
    if len(sys.argv) != 3:
        print("usage: table.py teams.json matches.csv", file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = json.load(f)
    names = {}  # normalized -> canonical
    stats = {}
    for t in teams:
        names.setdefault(" ".join(str(t).split()).casefold(), t)
        stats.setdefault(t, [0, 0, 0])

    def lookup(s):
        return names.get(" ".join((s or "").split()).casefold())

    seen = {}  # (round, team) -> row key
    done = set()
    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for lineno, row in enumerate(reader, 1):
            row = [c.strip() for c in row]
            if not any(row):
                continue
            if header is None:
                header = [c.lower() for c in row]
                if "home" in header:
                    continue
                header = ["round", "home", "away", "home_goals", "away_goals"]
            d = dict(zip(header, row))
            if len(row) < 5 and not all(k in d for k in header[:5]):
                warn(f"line {lineno}: too few columns, skipped")
                continue
            r = to_int(d.get("round"))
            hg = to_int(d.get("home_goals"))
            ag = to_int(d.get("away_goals"))
            h = lookup(d.get("home"))
            a = lookup(d.get("away"))
            if r is None or r < 1 or hg is None or ag is None or hg < 0 or ag < 0:
                warn(f"line {lineno}: invalid number, skipped")
                continue
            if h is None or a is None:
                warn(f"line {lineno}: unknown team, skipped")
                continue
            if h == a:
                warn(f"line {lineno}: team plays itself, skipped")
                continue
            key = (r, h, a, hg, ag)
            if key in done:
                warn(f"line {lineno}: duplicate match, skipped")
                continue
            if (r, h) in seen or (r, a) in seen:
                warn(f"line {lineno}: team already plays in round {r}, skipped")
                continue
            done.add(key)
            seen[(r, h)] = seen[(r, a)] = True
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    out = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
           for t, s in stats.items()]
    out.sort(key=lambda o: (-o["points"], -o["goal_difference"], o["team"]))
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
