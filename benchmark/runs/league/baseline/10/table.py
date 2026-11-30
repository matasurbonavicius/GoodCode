import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s):
    s = s.strip()
    if not s.isdigit():
        f = float(s)
        if f != int(f):
            raise ValueError(s)
        return int(f)
    return int(s)


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = [str(t).strip() for t in json.load(f)]
    lookup = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    seen = set()  # (round, team)

    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for n, row in enumerate(reader, 1):
            row = [c.strip() for c in row]
            if not any(row):
                continue
            if header is None:
                header = [c.casefold() for c in row]
                if "home" in header:
                    continue
                header = ["round", "home", "away", "home_goals", "away_goals"]
            try:
                if len(row) < 5:
                    raise ValueError("too few columns")
                d = dict(zip(header, row))
                rnd = to_int(d["round"])
                h = lookup[d["home"].casefold()]
                a = lookup[d["away"].casefold()]
                hg = to_int(d["home_goals"])
                ag = to_int(d["away_goals"])
                if h == a or rnd < 1 or hg < 0 or ag < 0:
                    raise ValueError("invalid values")
            except (KeyError, ValueError) as e:
                warn("line %d skipped (%s): %s" % (n, e, ",".join(row)))
                continue
            if (rnd, h) in seen or (rnd, a) in seen:
                warn("line %d skipped (team already played in round %d): %s" % (n, rnd, ",".join(row)))
                continue
            seen.add((rnd, h))
            seen.add((rnd, a))
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    out = [
        {"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
        for t, s in stats.items()
    ]
    out.sort(key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))
    print(json.dumps(out))


main()
