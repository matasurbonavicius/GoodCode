import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def whole(s, minimum):
    s = (s or "").strip()
    try:
        n = int(s)
    except ValueError:
        try:
            f = float(s)
        except ValueError:
            return None
        if f != int(f):
            return None
        n = int(f)
    return n if n >= minimum else None


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = json.load(f)
    # lookup by normalised (trimmed, case-folded) name -> canonical name
    canon = {}
    for t in teams:
        canon.setdefault(" ".join(str(t).split()).casefold(), t)
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd

    seen = {}   # (round, team) -> match key
    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for lineno, row in enumerate(reader, 1):
            if not row or all(not c.strip() for c in row):
                continue
            if header is None:
                header = [c.strip().casefold() for c in row]
                try:
                    idx = [header.index(k) for k in
                           ("round", "home", "away", "home_goals", "away_goals")]
                except ValueError:
                    sys.exit("matches.csv: missing expected header columns")
                continue
            try:
                r, h, a, hg, ag = [row[i] for i in idx]
            except IndexError:
                warn(f"line {lineno}: too few columns, skipped")
                continue
            r = whole(r, 1)
            hg = whole(hg, 0)
            ag = whole(ag, 0)
            h = canon.get(" ".join(h.split()).casefold())
            a = canon.get(" ".join(a.split()).casefold())
            if r is None or hg is None or ag is None or h is None or a is None or h == a:
                warn(f"line {lineno}: invalid row, skipped")
                continue
            key = (r, h, a, hg, ag)
            clash = [seen[(r, t)] for t in (h, a) if (r, t) in seen]
            if clash:
                if all(c == key for c in clash) and len(clash) == 2:
                    warn(f"line {lineno}: duplicate row, skipped")
                else:
                    warn(f"line {lineno}: team already played in round {r}, skipped")
                continue
            seen[(r, h)] = seen[(r, a)] = key
            stats[h][0] += 1
            stats[a][0] += 1
            stats[h][2] += hg - ag
            stats[a][2] += ag - hg
            if hg > ag:
                stats[h][1] += 3
            elif hg < ag:
                stats[a][1] += 3
            else:
                stats[h][1] += 1
                stats[a][1] += 1

    rows = [{"team": t, "played": s[0], "points": s[1], "goal_difference": s[2]}
            for t, s in stats.items()]
    rows.sort(key=lambda x: (-x["points"], -x["goal_difference"], x["team"]))
    print(json.dumps(rows))


main()
