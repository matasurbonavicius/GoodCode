import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s, minimum):
    s = (s or "").strip()
    if not s.isascii() or not s.isdigit():
        raise ValueError("not a whole number: %r" % s)
    n = int(s)
    if n < minimum:
        raise ValueError("out of range: %r" % s)
    return n


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = json.load(f)
    canon = {t.strip().casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd

    seen = {}  # (round, team) -> match key
    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for row in reader:
            if not any(c.strip() for c in row):
                continue
            if header is None:
                header = [c.strip().casefold() for c in row]
                continue
            lineno = reader.line_num
            try:
                d = dict(zip(header, row))
                rnd = to_int(d.get("round"), 1)
                h = canon.get((d.get("home") or "").strip().casefold())
                a = canon.get((d.get("away") or "").strip().casefold())
                if h is None or a is None:
                    raise ValueError("unknown team")
                if h == a:
                    raise ValueError("team plays itself")
                hg = to_int(d.get("home_goals"), 0)
                ag = to_int(d.get("away_goals"), 0)
            except ValueError as e:
                warn("line %d skipped: %s" % (lineno, e))
                continue
            key = (rnd, h, a, hg, ag)
            prev = [seen.get((rnd, t)) for t in (h, a)]
            if any(p is not None for p in prev):
                if prev[0] == key and prev[1] == key:
                    warn("line %d skipped: duplicate match" % lineno)
                else:
                    warn("line %d skipped: team already plays in round %d" % (lineno, rnd))
                continue
            seen[(rnd, h)] = seen[(rnd, a)] = key
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    out = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
           for t, s in stats.items()]
    out.sort(key=lambda r: (-r["points"], -r["goal_difference"], r["team"]))
    print(json.dumps(out))


main()
