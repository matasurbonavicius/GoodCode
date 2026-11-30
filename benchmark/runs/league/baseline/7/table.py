import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s):
    s = (s or "").strip()
    if not s.isdigit():  # whole numbers only (also rejects "-1", "2.5", "")
        raise ValueError(s)
    return int(s)


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = [str(t).strip() for t in json.load(f)]
    canon = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    seen = set()  # (round, team) pairs already used
    seen_rows = set()

    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for rec in reader:
            if not any(c.strip() for c in rec):
                continue
            if header is None:
                header = [c.strip().casefold() for c in rec]
                try:
                    idx = [header.index(k) for k in
                           ("round", "home", "away", "home_goals", "away_goals")]
                except ValueError:
                    sys.exit("matches.csv: missing required columns")
                continue
            line = reader.line_num
            try:
                vals = [rec[i] for i in idx]
                rnd = to_int(vals[0])
                if rnd < 1:
                    raise ValueError
                hg, ag = to_int(vals[3]), to_int(vals[4])
                h = canon[vals[1].strip().casefold()]
                a = canon[vals[2].strip().casefold()]
                if h == a:
                    raise ValueError
            except (ValueError, KeyError, IndexError):
                warn("line %d skipped (invalid): %r" % (line, rec))
                continue
            key = (rnd, h, a, hg, ag)
            if key in seen_rows:
                warn("line %d skipped (duplicate row)" % line)
                continue
            if (rnd, h) in seen or (rnd, a) in seen:
                warn("line %d skipped (team already plays in round %d)" % (line, rnd))
                continue
            seen_rows.add(key)
            seen.add((rnd, h)); seen.add((rnd, a))
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    rows = sorted(stats.items(), key=lambda kv: (-kv[1][1], -kv[1][2], kv[0]))
    print(json.dumps([{"team": t, "played": s[0], "points": s[1],
                       "goal_difference": s[2]} for t, s in rows]))


main()
