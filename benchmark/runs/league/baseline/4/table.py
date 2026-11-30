import csv, json, sys, re


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def to_int(s, minimum):
    s = (s or "").strip()
    if not re.fullmatch(r"\+?\d+(\.0+)?", s):
        return None
    v = int(s.split(".")[0])
    return v if v >= minimum else None


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = [str(t).strip() for t in json.load(f)]
    lookup = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    busy = set()  # (round, team)

    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for lineno, row in enumerate(reader, 1):
            if not row or all(not c.strip() for c in row):
                continue
            if header is None:
                header = [c.strip().lower() for c in row]
                try:
                    idx = [header.index(c) for c in
                           ("round", "home", "away", "home_goals", "away_goals")]
                except ValueError:
                    sys.exit("matches.csv: missing required columns")
                continue
            try:
                r, h, a, hg, ag = (row[i] for i in idx)
            except IndexError:
                warn(f"line {lineno}: too few fields, skipped")
                continue
            h = lookup.get(h.strip().casefold())
            a = lookup.get(a.strip().casefold())
            rnd = to_int(r, 1)
            hg = to_int(hg, 0)
            ag = to_int(ag, 0)
            if h is None or a is None or h == a or rnd is None or hg is None or ag is None:
                warn(f"line {lineno}: invalid row, skipped")
                continue
            if (rnd, h) in busy or (rnd, a) in busy:
                warn(f"line {lineno}: team already played in round {rnd} (duplicate?), skipped")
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
