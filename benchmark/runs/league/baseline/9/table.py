import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s):
    s = (s or "").strip()
    if not s.isdigit():  # whole numbers only
        raise ValueError(s)
    return int(s)


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = [str(t).strip() for t in json.load(f)]
    lookup = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    busy = set()  # (round, team)

    with open(sys.argv[2], newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = None
        for lineno, row in enumerate(reader, 1):
            row = [c.strip() for c in row]
            if not any(row):
                continue
            if header is None:
                header = [c.casefold() for c in row]
                try:
                    idx = [header.index(c) for c in
                           ("round", "home", "away", "home_goals", "away_goals")]
                except ValueError:
                    sys.exit("matches.csv: missing required header columns")
                continue
            try:
                r, h, a, hg, ag = (row[i] for i in idx)
                rnd, hg, ag = to_int(r), to_int(hg), to_int(ag)
                if rnd < 1:
                    raise ValueError(r)
                h, a = lookup[h.casefold()], lookup[a.casefold()]
                if h == a:
                    raise ValueError("same team")
            except (ValueError, KeyError, IndexError):
                warn("line %d skipped (invalid): %s" % (lineno, ",".join(row)))
                continue
            if (rnd, h) in busy or (rnd, a) in busy:
                warn("line %d skipped (team already played in round %d): %s"
                     % (lineno, rnd, ",".join(row)))
                continue
            busy.add((rnd, h))
            busy.add((rnd, a))
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    out = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
           for t, s in stats.items()]
    out.sort(key=lambda d: (-d["points"], -d["goal_difference"], d["team"]))
    print(json.dumps(out))


main()
