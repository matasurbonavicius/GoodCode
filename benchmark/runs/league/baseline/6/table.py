import csv, json, sys


def warn(msg):
    print("warning: " + msg, file=sys.stderr)


def whole(s, minimum):
    s = (s or "").strip()
    if not s.isascii() or not s.isdigit():
        return None
    n = int(s)
    return n if n >= minimum else None


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: table.py teams.json matches.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        teams = [t.strip() for t in json.load(f)]
    lookup = {t.casefold(): t for t in teams}
    stats = {t: [0, 0, 0] for t in teams}  # played, points, gd
    seen = set()  # (round, team)

    with open(sys.argv[2], encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = None
        for lineno, row in enumerate(reader, 1):
            row = [c.strip() for c in row]
            if not any(row):
                continue
            if header is None:
                header = [c.casefold() for c in row]
                if header[:5] != ["round", "home", "away", "home_goals", "away_goals"]:
                    sys.exit("matches.csv: unexpected header")
                continue
            if len(row) != 5:
                warn(f"line {lineno}: wrong number of fields, skipped")
                continue
            rnd = whole(row[0], 1)
            hg, ag = whole(row[3], 0), whole(row[4], 0)
            h, a = lookup.get(row[1].casefold()), lookup.get(row[2].casefold())
            if rnd is None or hg is None or ag is None:
                warn(f"line {lineno}: bad number, skipped")
                continue
            if h is None or a is None or h == a:
                warn(f"line {lineno}: unknown team or same team twice, skipped")
                continue
            if (rnd, h) in seen or (rnd, a) in seen:
                warn(f"line {lineno}: team already played in round {rnd}, skipped")
                continue
            seen.add((rnd, h))
            seen.add((rnd, a))
            for t, gf, ga in ((h, hg, ag), (a, ag, hg)):
                s = stats[t]
                s[0] += 1
                s[1] += 3 if gf > ga else 1 if gf == ga else 0
                s[2] += gf - ga

    order = sorted(teams, key=lambda t: (-stats[t][1], -stats[t][2], t))
    print(json.dumps([{"team": t, "played": stats[t][0], "points": stats[t][1],
                       "goal_difference": stats[t][2]} for t in order]))


main()
