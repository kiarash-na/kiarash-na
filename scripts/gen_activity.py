#!/usr/bin/env python3
"""Render assets/activity.svg: the live GitHub activity card on the profile README.

Runs daily from .github/workflows/activity.yml using the repo's GITHUB_TOKEN (GitHub GraphQL API,
public profile data only). Style matches kiara.sh: void black, #F85028, Orbitron + Geist Mono.

Local layout test without a token:  python scripts/gen_activity.py --data sample.json --out /tmp/a.svg
"""
import argparse, base64, datetime as dt, io, json, os, urllib.request
from fontTools.ttLib import TTFont
from fontTools import subset

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORB = os.path.join(HERE, "fonts", "orbitron-latin-800-normal.woff2")
MONO = os.path.join(HERE, "fonts", "geist-mono-latin-500-normal.woff2")

OR, BG, WHITE, GREY, DIM, LINE = "#F85028", "#0d0d0d", "#f2f2f2", "#9a9a9a", "#6a6a6a", "#262626"
LEVELS = ["#1a1a1a", "#4a1e10", "#7e2e15", "#bd4320", OR]
LANG_COLS = [OR, "#2a8c89", "#8a7330", "#7d2f72", "#b8482a", "#4a4a4a"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": f"{login}-profile-activity"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if res.get("errors"):
        raise SystemExit(f"GraphQL errors: {res['errors']}")
    u = res["data"]["user"]
    cc = u["contributionsCollection"]
    days = [{"date": d["date"], "count": d["contributionCount"]}
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs, stars = {}, 0
    for n in u["repositories"]["nodes"]:
        stars += n["stargazerCount"]
        for e in n["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    return dict(total=cc["contributionCalendar"]["totalContributions"], days=days,
                commits=cc["totalCommitContributions"], prs=cc["totalPullRequestContributions"],
                reviews=cc["totalPullRequestReviewContributions"], issues=cc["totalIssueContributions"],
                stars=stars, followers=u["followers"]["totalCount"], repos=u["repositories"]["totalCount"],
                languages=sorted(langs.items(), key=lambda kv: -kv[1]))


def streaks(counts):
    longest = run = 0
    for c in counts:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today isn't over yet
        i -= 1
    current = 0
    while i >= 0 and counts[i] > 0:
        current += 1
        i -= 1
    return current, longest


def levels(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return [0] * len(counts)
    q = [nz[int(len(nz) * p) - 1 if int(len(nz) * p) else 0] for p in (.25, .5, .75)]
    return [0 if c == 0 else 1 if c <= q[0] else 2 if c <= q[1] else 3 if c <= q[2] else 4 for c in counts]


def font_face(family, path, text):
    o = subset.Options(); o.flavor = "woff2"; o.layout_features = ["kern"]; o.name_IDs = []
    o.notdef_outline = False; o.hinting = False
    f = TTFont(path); s = subset.Subsetter(o); s.populate(text="".join(sorted(set(text))) + " "); s.subset(f)
    b = io.BytesIO(); f.flavor = "woff2"; f.save(b)
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{base64.b64encode(b.getvalue()).decode()}) format('woff2')}}"


def render(d, synced):
    W, H = 1200, 566
    mono = TTFont(MONO)
    CELL = mono["hmtx"][mono.getBestCmap()[ord("a")]][0] / mono["head"].unitsPerEm
    cw = lambda s, size, ls=0: len(s) * (CELL * size + ls)
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    used = {"orb": set(), "mono": set()}

    def T(kind, x, y, s, size, fill, extra=""):
        s = str(s); used[kind].update(s)
        fam = "Orb" if kind == "orb" else "GMono"
        return f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" fill="{fill}" {extra}>{esc(s)}</text>'

    days = d["days"]
    counts = [x["count"] for x in days]
    cur, longest = streaks(counts)
    best = max(days, key=lambda x: x["count"]) if days else {"count": 0, "date": ""}
    lv = levels(counts)
    active = sum(1 for c in counts if c > 0)
    b = []
    b.append(f'<rect width="{W}" height="{H}" fill="{BG}"/><rect width="{W}" height="{H}" fill="url(#dots)"/>')
    # title bar
    b.append(f'<rect width="{W}" height="42" fill="#111"/><line x1="0" y1="42" x2="{W}" y2="42" stroke="{LINE}"/>')
    b.append(T("mono", 24, 26.5, "GITHUB_ACTIVITY.LOG", 15, WHITE))
    st = f"SYNC: {synced} | AUTO-UPDATES DAILY"
    b.append(T("mono", W - 24 - cw(st, 14), 26, st, 14, OR))
    b.append(f'<circle class="pulse" cx="{W - 24 - cw(st, 14) - 14:.1f}" cy="21.5" r="4" fill="{OR}"/>')
    # headline number
    b.append(T("mono", 40, 84, "[ CONTRIBUTIONS // LAST 12 MONTHS ]", 14, OR, 'letter-spacing="1"'))
    b.append(T("orb", 40, 166, f'{d["total"]:,}', 72, OR))
    b.append(f'<line x1="480" y1="66" x2="480" y2="196" stroke="{LINE}"/>')
    kpis = [(f"{cur}d", "CURRENT STREAK"), (f"{longest}d", "LONGEST STREAK"), (f'{best["count"]}', "BEST DAY"),
            (f'{d["commits"]:,}', "COMMITS"), (f'{d["prs"]:,}', "PULL REQUESTS"), (f'{active}', "ACTIVE DAYS")]
    for i, (v, lab) in enumerate(kpis):
        x = 520 + (i % 3) * 216
        y = 104 + (i // 3) * 68
        b.append(T("orb", x, y, v, 30, WHITE if i else OR))
        b.append(T("mono", x, y + 22, lab, 12.5, GREY, 'letter-spacing="1"'))
    b.append(f'<line x1="24" y1="218" x2="{W - 24}" y2="218" stroke="{LINE}"/>')

    # heatmap
    first = dt.date.fromisoformat(days[0]["date"]) if days else dt.date.today()
    off = (first.weekday() + 1) % 7  # Sunday-first rows, like GitHub
    ncols = (len(days) + off + 6) // 7
    gx, gy, gw = 40, 272, W - 80
    pitch = min(21.0, gw / ncols)
    cs = pitch - 4
    grid, flashes, months = [], [], []
    last_month = None
    for i, (x, l) in enumerate(zip(days, lv)):
        col, row = (i + off) // 7, (i + off) % 7
        cx, cy = gx + col * pitch, gy + row * pitch
        grid.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cs:.1f}" height="{cs:.1f}" rx="2" fill="{LEVELS[l]}"/>')
        dd = dt.date.fromisoformat(x["date"])
        if dd.day <= 7 and row == 0 or (i == 0 and dd.day <= 20):
            if dd.month != last_month and (not months or col - months[-1][0] >= 3):
                months.append((col, dd.strftime("%b").upper()))
                last_month = dd.month
    if days:
        i = len(days) - 1
        col, row = (i + off) // 7, (i + off) % 7
        tx, ty = gx + col * pitch, gy + row * pitch
        grid.append(f'<rect class="today" x="{tx - 2:.1f}" y="{ty - 2:.1f}" width="{cs + 4:.1f}" height="{cs + 4:.1f}" rx="3" '
                    f'fill="none" stroke="{WHITE}" stroke-width="1.5"/>')
    b.append("".join(grid))
    for col, name in months:
        b.append(T("mono", gx + col * pitch, gy + 7 * pitch + 18, name, 12.5, DIM, 'letter-spacing="1"'))
    # sailing boat sweeps the year; columns light up as it passes
    P, TRAVEL = 12.0, 9.0
    x0, dist = gx - 34, ncols * pitch + 68
    for c in range(ncols):
        t = ((gx + c * pitch + cs / 2) - x0) / dist * TRAVEL
        flashes.append(f'<rect class="fl" style="animation-delay:{t:.2f}s" x="{gx + c * pitch:.1f}" y="{gy:.1f}" '
                       f'width="{cs:.1f}" height="{7 * pitch - 4:.1f}" rx="2" fill="#fff"/>')
    b.append("".join(flashes))
    by = gy - 14
    b.append(f'<g class="sail"><g transform="translate({x0} {by})"><g class="bob">'
             f'<path d="M-46 4.5H-16" stroke="url(#wake)" stroke-width="2" stroke-linecap="round"/>'
             f'<path d="M-15 0H15L10 7H-10Z" fill="{WHITE}"/><path d="M0 0V-24" stroke="{WHITE}" stroke-width="1.6"/>'
             f'<path d="M1.5 -23L1.5 -3L14 -3Z" fill="{OR}"/><path d="M-1.5 -20L-1.5 -4L-10 -4Z" fill="#c9c9c9"/>'
             f'<path d="M0 -24L6 -26.5L0 -29Z" fill="{OR}"/></g></g></g>')

    # languages
    langs = d.get("languages") or []
    total = sum(s for _, s in langs) or 1
    top = [(n, s / total) for n, s in langs[:5]]
    rest = 1 - sum(p for _, p in top)
    if rest > 0.005:
        top.append(("Other", rest))
    ly = 482
    b.append(T("mono", 40, ly, "[ LANGUAGES ]", 13, OR, 'letter-spacing="1"'))
    x = 40
    bw = W - 80
    b.append(f'<g class="grow" style="transform-origin:40px {ly + 18}px">')
    for k, (n, p) in enumerate(top):
        w = bw * p
        b.append(f'<rect x="{x:.1f}" y="{ly + 14}" width="{max(w - 3, 1):.1f}" height="9" fill="{LANG_COLS[k % len(LANG_COLS)]}"/>')
        x += w
    b.append("</g>")
    x = 40
    for k, (n, p) in enumerate(top):
        lab = f"{n} {p * 100:.1f}%"
        b.append(f'<rect x="{x:.1f}" y="{ly + 40}" width="10" height="10" fill="{LANG_COLS[k % len(LANG_COLS)]}"/>')
        b.append(T("mono", x + 16, ly + 49.5, lab, 13, GREY))
        x += 16 + cw(lab, 13) + 28
    bits = [(d["repos"], "public repos"), (d["followers"], "followers"), (d["stars"], "stars"),
            (d["reviews"], "reviews"), (d["issues"], "issues")]
    foot = " · ".join(f"{n:,} {lab}" for n, lab in bits if n)
    b.append(T("mono", W - 40 - cw(foot, 12.5), ly, foot, 12.5, DIM))

    b.append(f'<rect width="{W}" height="{H}" fill="url(#scan)"/>')
    b.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="13.5" fill="none" stroke="#2a2a2a"/>')

    css = (font_face("Orb", ORB, "".join(used["orb"])) + font_face("GMono", MONO, "".join(used["mono"])) +
           f"@keyframes sail{{0%{{transform:translateX(0)}}{TRAVEL / P * 100:.1f}%,100%{{transform:translateX({dist}px)}}}}"
           f".sail{{animation:sail {P}s linear infinite}}"
           "@keyframes bob{0%,100%{transform:translateY(0) rotate(-3deg)}50%{transform:translateY(2px) rotate(3deg)}}"
           ".bob{animation:bob 1.6s ease-in-out infinite;transform-box:fill-box;transform-origin:50% 100%}"
           "@keyframes fl{0%{opacity:.4}7%,100%{opacity:0}}.fl{opacity:0;animation:fl " + f"{P}s linear infinite}}"
           "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.2}}.pulse{animation:pulse 1.6s ease-in-out infinite}"
           ".today{animation:pulse 1.6s ease-in-out infinite}"
           "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}.grow{animation:grow 1.4s .3s cubic-bezier(.2,.8,.2,1) both}")
    defs = ('<defs><pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1" fill="#fff" fill-opacity=".05"/></pattern>'
            '<pattern id="scan" width="6" height="3" patternUnits="userSpaceOnUse"><rect width="6" height="1" fill="#000" fill-opacity=".22"/></pattern>'
            f'<linearGradient id="wake" x1="0" x2="1"><stop offset="0" stop-color="{OR}" stop-opacity="0"/><stop offset="1" stop-color="{OR}" stop-opacity=".7"/></linearGradient>'
            f'<clipPath id="round"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>')
    alt = (f'{d["total"]:,} GitHub contributions in the last 12 months; current streak {cur} days, longest {longest} days; '
           f'{d["commits"]:,} commits, {d["prs"]:,} pull requests, {active} active days. Synced {synced}.')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{esc(alt)}">'
            f'<title>{esc(alt)}</title><style>{css}</style>{defs}<g clip-path="url(#round)">{"".join(b)}</g></svg>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("GH_USER", "kiarash-na"))
    ap.add_argument("--data", help="JSON file with pre-fetched data (layout testing)")
    ap.add_argument("--out", default=os.path.join(ROOT, "assets", "activity.svg"))
    a = ap.parse_args()
    if a.data:
        data = json.load(open(a.data))
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        data = fetch(a.user, token)
    synced = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    svg = render(data, synced)
    with open(a.out, "w") as f:
        f.write(svg)
    print(f"wrote {a.out}: {data['total']} contributions, {len(svg)} bytes")


if __name__ == "__main__":
    main()
