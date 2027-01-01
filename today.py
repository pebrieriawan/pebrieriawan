"""Generate dark_mode.svg and light_mode.svg for the GitHub profile README.

Run daily by GitHub Actions. Only Uptime and GitHub Stats change automatically;
edit the other rows in rows(). The contact email comes from the PROFILE_EMAIL
repository variable. Standard library only.
"""
import json
import os
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

USER = "pebrieriawan"
BIRTH = datetime(2004, 2, 13, 10, 0, tzinfo=ZoneInfo("Asia/Makassar"))
EMAIL = os.environ.get("PROFILE_EMAIL") or "set PROFILE_EMAIL"
TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "stats.json")

WIDTH = 58
PALETTE = {
    "dark": dict(bg="#161b22", ink="#c9d1d9", key="#ffa657", val="#a5d6ff",
                 cc="#616e7f", add="#3fb950", dele="#f85149", line="#c9d1d9", fill="#8b949e"),
    "light": dict(bg="#f6f8fa", ink="#24292f", key="#953800", val="#0a3069",
                  cc="#c2cfde", add="#1a7f37", dele="#cf222e", line="#24292f", fill="#24292f"),
}
DOT = 0.9
BITS = [(0, 0, 1), (0, 1, 2), (0, 2, 4), (1, 0, 8), (1, 1, 16), (1, 2, 32), (0, 3, 64), (1, 3, 128)]


def uptime(now=None):
    n = (now or datetime.now(timezone.utc)).astimezone(BIRTH.tzinfo)
    y, m, d = n.year - BIRTH.year, n.month - BIRTH.month, n.day - BIRTH.day
    if d < 0:
        m -= 1
        d += datetime.fromordinal(n.replace(day=1).toordinal() - 1).day
    if m < 0:
        m += 12
        y -= 1
    unit = lambda v, w: f"{v} {w}{'' if v == 1 else 's'}"
    return f"{unit(y, 'year')}, {unit(m, 'month')} and {unit(d, 'day')}"


def api(url, body=None, tries=6):
    headers = {"Authorization": f"bearer {TOKEN}", "User-Agent": USER,
               "Accept": "application/vnd.github+json"}
    data = json.dumps(body).encode() if body is not None else None
    for _ in range(tries):
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            if r.status == 202:
                time.sleep(4)
                continue
            return json.loads(r.read() or b"null")
    return None


def gql(query, **variables):
    out = api("https://api.github.com/graphql", {"query": query, "variables": variables})
    if out.get("errors"):
        raise RuntimeError(out["errors"])
    return out["data"]


def fetch_stats():
    base = gql("""query($u:String!){user(login:$u){
        createdAt followers{totalCount}
        owned:repositories(ownerAffiliations:OWNER){totalCount}
        all:repositories(ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){totalCount}}}""",
               u=USER)["user"]

    stars, repos, cursor = 0, [], None
    while True:
        page = gql("""query($u:String!,$c:String){user(login:$u){repositories(first:100,after:$c,ownerAffiliations:OWNER){
            pageInfo{hasNextPage endCursor} nodes{name isFork stargazerCount}}}}""",
                   u=USER, c=cursor)["user"]["repositories"]
        for r in page["nodes"]:
            stars += r["stargazerCount"]
            if not r["isFork"]:
                repos.append(r["name"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    commits = 0
    for year in range(int(base["createdAt"][:4]), datetime.now(timezone.utc).year + 1):
        c = gql("""query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
            contributionsCollection(from:$f,to:$t){totalCommitContributions}}}""",
                u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z")
        commits += c["user"]["contributionsCollection"]["totalCommitContributions"]

    add = dele = 0
    for name in repos:
        people = api(f"https://api.github.com/repos/{USER}/{name}/stats/contributors") or []
        for person in people:
            if (person.get("author") or {}).get("login", "").lower() == USER.lower():
                for w in person["weeks"]:
                    add += w["a"]
                    dele += w["d"]

    return dict(repos=base["owned"]["totalCount"], contributed=base["all"]["totalCount"],
                stars=stars, commits=commits, followers=base["followers"]["totalCount"],
                add=add, dele=dele)


def stats():
    try:
        s = fetch_stats()
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump(s, f, indent=2)
        return s
    except (urllib.error.URLError, RuntimeError, KeyError, TypeError) as e:
        print("Could not fetch stats, using cache:", e)
        with open(CACHE) as f:
            return json.load(f)


def cells(t):
    """Monospace columns used by t; Japanese characters take two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in t)


def dots(n):
    return " " + "." * max(1, n) + " "


def kv(k, v):
    return [("cc", ". "), ("key", k), ("cc", ":"), ("cc", dots(WIDTH - (5 + cells(k) + cells(v)))), ("val", v)]


def head(t):
    return [("ink", t + " "), ("ink", "-" * (WIDTH - len(t) - 1))]


def section(t):
    return [("ink", "- " + t + " "), ("ink", "-" * (WIDTH - cells(t) - 3))]


def pair(k1, v1, k2, v2):
    left = [("cc", ". "), ("key", k1), ("cc", ":"), ("cc", dots(29 - (5 + len(k1) + len(v1)))), ("val", v1)]
    right_width = WIDTH - 29 - 3
    return left + [("cc", " | "), ("key", k2), ("cc", ":"),
                   ("cc", dots(right_width - (3 + len(k2) + len(v2)))), ("val", v2)]


def loc(s):
    k, v = "Lines of Code on GitHub", f"{s['add'] - s['dele']:,}"
    a, x = f"{s['add']:,}++", f"{s['dele']:,}--"
    tail = len(v) + 3 + len(a) + 2 + len(x) + 2
    return [("cc", ". "), ("key", k), ("cc", ":"), ("cc", dots(WIDTH - (5 + len(k) + tail))),
            ("val", v), ("val", " ( "), ("add", a), ("val", ", "), ("dele", x), ("val", " )")]


def rows(s):
    return [
        head("pebrieriawan@github"),
        kv("OS", "Linux and Windows"),
        kv("Uptime", uptime()),
        kv("Host", "127.0.0.1"),
        kv("Kernel", "4.0.4-sleep-not-found"),
        kv("IDE", "VS Code and JetBrains IDEs"),
        [],
        kv("Languages.Programming", "PHP, JavaScript, Kotlin and C++"),
        kv("Languages.Computer", "HTML5, CSS3 and MySQL"),
        kv("Languages.Real", "Indonesian and English"),
        kv("Frameworks", "Laravel, React and SvelteKit"),
        kv("Learning", "Python, Go, Rust and Flutter"),
        [],
        kv("Hobbies.Reading", "Light Novel"),
        kv("Hobbies.Comics", "Manga, Manhwa and Manhua"),
        kv("Hobbies.Watching", "Anime and Movies"),
        kv("Interests", "Open Source, Linux and AI"),
        kv("Flower", "彼岸花 / Higanbana"),
        [],
        section("Contact"),
        kv("Email", EMAIL),
        kv("GitHub", USER),
        kv("Location", "Bali, Indonesia"),
        [],
        section("GitHub Stats"),
        pair("Repos", f"{s['repos']} {{Contributed: {s['contributed']}}}", "Stars", f"{s['stars']}"),
        pair("Commits", f"{s['commits']:,}", "Followers", f"{s['followers']}"),
        loc(s),
    ]


def art_path(lines):
    """One round dot per braille dot, as short relative moves on a whole-number grid."""
    dots = sorted((r * 4 + by, k * 2 + bx) for r, line in enumerate(lines) for k, ch in enumerate(line)
                  for bx, by, bit in BITS if ord(ch) > 0x2800 and (ord(ch) - 0x2800) & bit)
    d, py, px = [], 0, 0
    for y, x in dots:
        d.append(f"m{x - px} {y - py}h0")
        py, px = y, x
    return "".join(d)


def svg(mode, info, line, fill):
    c = PALETTE[mode]
    top, lh, cw = 30, 20, 9.6
    h = top + len(info) * lh + 10
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="985" height="{h}" viewBox="0 0 985 {h}">',
           f'<rect width="985" height="{h}" rx="15" fill="{c["bg"]}"/>',
           f'<g transform="translate(15 16) scale({360 / (len(line[0]) * 2):.5g} {len(info) * lh / (len(line) * 4):.5g}) translate(.5 .5)" '
           f'stroke-width="{DOT}" stroke-linecap="round" fill="none">'
           f'<path d="{art_path(fill)}" stroke="{c["fill"]}"/><path d="{art_path(line)}" stroke="{c["line"]}"/></g>',
           '<g font-family="Consolas,\'JetBrains Mono\',monospace,\'Yu Gothic\',\'Hiragino Sans\',\'Noto Sans CJK JP\'" font-size="16" xml:space="preserve" style="white-space:pre">']
    for i, segs in enumerate(info):
        if not segs:
            continue
        n = sum(cells(t) for _, t in segs)
        spans = "".join(f'<tspan fill="{c[k]}">{escape(t, quote=False).replace(" ", chr(160))}</tspan>' for k, t in segs)
        out.append(f'<text x="390" y="{top + i * lh}" textLength="{n * cw:.1f}" lengthAdjust="spacingAndGlyphs">{spans}</text>')
    out.append("</g></svg>")
    return "\n".join(out)


def main():
    info = rows(stats())
    for mode in ("dark", "light"):
        with open(os.path.join(HERE, "art.txt"), encoding="utf-8") as f:
            line, fill = (part.split("\n") for part in f.read().split("\n\n"))
        with open(os.path.join(HERE, f"{mode}_mode.svg"), "w", encoding="utf-8") as f:
            f.write(svg(mode, info, line, fill))
    print("SVGs updated:", uptime())


if __name__ == "__main__":
    main()
