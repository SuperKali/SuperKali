#!/usr/bin/env python3
"""Draws the README graphics in assets/ from public data. Standard library only."""
import base64
import datetime as dt
import json
import math
import os
import pathlib
import re
import time
import urllib.error
import urllib.request

LOGIN = "SuperKali"
SINCE = 2024
FORKS = {"armbian/imager": "SuperKali/armbian-imager"}  # GitHub does not count commits in forks: fork, repo it replaces
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
SRC = OUT / "src"
FULL, CARD = 828, 411  # one grid: five boards, two cards or nine tools in a row
FONT = "Manrope,'Segoe UI',-apple-system,BlinkMacSystemFont,Ubuntu,'Noto Sans',Helvetica,Arial,sans-serif"

THEMES = {
    "dark": dict(card="#1a2029", card2="#12171e", glow=.34, border="#2d343d", ink="#e6edf3", mute="#9198a1", title="#58a6ff", track="#30363d",
                 blue="#58a6ff", green="#3fb950", purple="#a371f7", yellow="#e3b341", orange="#f78166", red="#ff7b72"),
    "light": dict(card="#ffffff", card2="#f8fafc", glow=.2, border="#d8dfe6", ink="#1f2328", mute="#59636e", title="#0969da", track="#e4e8ec",
                  blue="#0969da", green="#1a7f37", purple="#8250df", yellow="#bf8700", orange="#d1470f", red="#cf222e"),
}

# logo, label, colour on dark, colour on light
TOOLS = [
    ("linux", "Linux", "#fcc624", "#1f2328"), ("u-boot", "U-Boot", None, None), ("openwrt", "OpenWrt", "#00b5e2", "#0093b8"),
    ("c", "C", "#a8b9cc", "#5c7ea6"), ("gnubash", "Bash", "#4eaa25", "#3d8a1c"), ("python", "Python", "#4b8bbe", "#3776ab"),
    ("rust", "Rust", "#dea584", "#a8512a"), ("typescript", "TypeScript", "#3f8ae0", "#3178c6"), ("docker", "Docker", "#2496ed", "#1d7fcc"),
]
BOARDS = [
    ("yy3588", "Youyeetoo YY3588", "Rockchip RK3588"), ("r1-v3", "Youyeetoo R1 v3", "Rockchip RK3588S"),
    ("friendlyelec-rk3588", "FriendlyElec RK3588", "Rockchip RK3588"), ("nanopi-r76s", "NanoPi R76S", "Rockchip RK3576"),
    ("nanopi-m5", "NanoPi M5", "Rockchip RK3576"), ("dragon-q8b", "Radxa Dragon Q8B", "Qualcomm SC8280XP"),
    ("dragon-q6a", "Radxa Dragon Q6A", "Qualcomm QCS6490"), ("uno-q", "Arduino UNO Q", "Qualcomm QRB2210"),
    ("odin3", "Ayn Odin3", "Qualcomm SM8750"), ("bpi-r3-mini", "Banana Pi R3 Mini", "MediaTek MT7986A"),
]
SHARED = {"friendlyelec-rk3588", "nanopi-m5", "dragon-q8b", "dragon-q6a", "uno-q", "odin3"}  # more than one BOARD_MAINTAINER
# slug, title, what it does, number of patches, subject to look for in Linus' tree
PATCHES = [
    ("yy3588", "YY3588 board support", "Device tree for a new board", 3, "Add Youyeetoo YY3588"),
    ("mclk", "RK3588 audio clocks", "I2S master clock out to the pins", 5, "add GATE_GRF clocks for I2S MCLK output to IO"),
    ("hdmirx", "YY3588 HDMI input", "Fixes the signal detect pin", 1, "fix HDMI-RX signal detect GPIO on yy3588"),
    ("mclk-fix", "RK3588 audio clock fix", "Leaves unused outputs running", 1, "don't disable unused I2S MCLK output gates"),
    ("power", "YY3588 power and LEDs", "GPU and NPU supplies", 2, "add GPU and NPU power domain supplies on yy3588"),
    ("codec", "YY3588 audio codec", "Uses the new RK3588 clock", 1, "use the I2S0 MCLK output gate for the yy3588 codec"),
]
HEADINGS = [("boards", "Boards I maintain"), ("patches", "Linux kernel patches"), ("projects", "Projects"), ("tools", "Tools I use"), ("activity", "Activity")]
VENDORS = {"Rockchip": "#2f81f7", "Qualcomm": "#6573f5", "MediaTek": "#ec9430"}
LINKS = [("globe", "superkali.me", "#58a6ff", "#0969da"), ("linkedin", "LinkedIn", "#4b9be8", "#0a66c2"), ("discord", "Discord", "#8590f7", "#5865f2"),
         ("telegram", "Telegram", "#2aabee", "#1d8cc4"), ("gmail", "Email", "#f0685c", "#d93f33")]


# data

def fetch(url, body=None):
    headers = {"User-Agent": "profile-readme"}
    if url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.dumps(body).encode() if body else None
    for wait in (2, 10, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code < 500 or not wait:
                raise
            time.sleep(wait)


def graphql(query, **variables):
    r = fetch("https://api.github.com/graphql", {"query": query, "variables": variables})
    if r.get("errors"):
        raise SystemExit(r["errors"])
    return r["data"]


def count(kind, query):
    return fetch(f"https://api.github.com/search/{kind}?per_page=1&q={query}")["total_count"]


LANGUAGES = " fragment L on Repository{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}"


def load():
    u = graphql("""query($l:String!){user(login:$l){
      contributionsCollection{contributionYears totalCommitContributions
        commitContributionsByRepository(maxRepositories:100){repository{nameWithOwner isPrivate ...L} contributions{totalCount}}}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{stargazerCount}}}}""" + LANGUAGES, l=LOGIN)["user"]
    c = u["contributionsCollection"]
    public = {r["repository"]["nameWithOwner"]: (r["contributions"]["totalCount"], r["repository"]["languages"]["edges"])
              for r in c["commitContributionsByRepository"] if not r["repository"]["isPrivate"]}
    year_ago = (dt.date.today() - dt.timedelta(days=365)).isoformat()
    for fork, source in FORKS.items():
        owner, name = fork.split("/")
        repo = graphql("query($o:String!,$n:String!){repository(owner:$o,name:$n){...L}}" + LANGUAGES, o=owner, n=name)["repository"]
        public.pop(source, None)
        public[fork] = (count("commits", f"author:{LOGIN}+repo:{fork}+author-date:%3E={year_ago}"), repo["languages"]["edges"])
    langs = {}
    for commits, edges in public.values():
        size = sum(e["size"] for e in edges)
        for e in edges:
            name, color = e["node"]["name"], e["node"]["color"] or "#8b949e"
            langs[name] = (langs.get(name, (0, ""))[0] + commits * e["size"] / size, color)
    years = " ".join(f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{contributionCalendar{{weeks{{contributionDays{{date contributionCount}}}}}}}}' for y in c["contributionYears"])
    days = {}
    for y in graphql("query($l:String!){user(login:$l){" + years + "}}", l=LOGIN)["user"].values():
        for w in y["contributionCalendar"]["weeks"]:
            days.update({d["date"]: d["contributionCount"] for d in w["contributionDays"]})
    prs, cursor = [], None
    while True:
        s = graphql("query($q:String!,$c:String){search(query:$q,type:ISSUE,first:100,after:$c){issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{mergedAt}}}}",
                    q=f"author:{LOGIN} is:pr is:merged is:public merged:>={SINCE}-01-01", c=cursor)["search"]
        prs += [n["mergedAt"][:10] for n in s["nodes"]]
        if not s["pageInfo"]["hasNextPage"]:
            break
        cursor = s["pageInfo"]["endCursor"]
    return dict(
        days=days, prs=prs, langs=langs,
        commits=sum(n for n, _ in public.values()), repos=len(public),
        stars=sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
        merged=count("issues", f"author:{LOGIN}+is:pr+is:merged+is:public"),
        reviews=count("issues", f"reviewed-by:{LOGIN}+-author:{LOGIN}+is:pr+is:public"),
        kernel=count("commits", f"author:{LOGIN}+repo:torvalds/linux"))


def load_patches():
    """Which patches are in Linus' tree. The others are still in linux-next."""
    mine = fetch(f"https://api.github.com/search/commits?per_page=100&q=author:{LOGIN}+repo:torvalds/linux")["items"]
    subjects = "\n".join(c["commit"]["message"].split("\n")[0] for c in mine)
    return {slug: subject in subjects for slug, _, _, _, subject in PATCHES}


def load_projects():
    cache = SRC / "projects.json"
    new = json.loads(cache.read_text()) if cache.exists() else {}
    new["imager"] = fetch("https://api.github.com/repos/armbian/imager")["stargazers_count"]
    new["bananawrt"] = fetch("https://api.github.com/repos/SuperKali/BananaWRT")["stargazers_count"]
    try:
        new["mirror"] = round(fetch("https://armbian.atomonetworks.com/stats/api/traffic")["total_gb"])
    except Exception as e:
        print("mirror stats not available, keeping the last value:", e)
    cache.write_text(json.dumps(new, indent=2) + "\n")
    return new


# drawing helpers

def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size, fill, weight=500, anchor="start", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" {extra}>{esc(s)}</text>'


def svg(w, h, title, body, css="", defs=""):
    css = "text{word-spacing:.08em}" + css
    still = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}" if "animation" in css else ""
    for weight in sorted(set(re.findall(r'font-weight="(\d+)"', body))):
        data = base64.b64encode((SRC / "fonts" / f"manrope-{weight}.woff2").read_bytes()).decode()
        css += f"@font-face{{font-family:Manrope;font-weight:{weight};src:url(data:font/woff2;base64,{data})}}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" font-family="{FONT}">'
            f"<title>{esc(title)}</title><style>{css}{still}</style><defs>{defs}</defs>{body}</svg>\n")


def frame(w, h, t, rx=10):
    return (f'<linearGradient id="k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["card"]}"/><stop offset="1" stop-color="{t["card2"]}"/></linearGradient>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx}" fill="url(#k)" stroke="{t["border"]}"/>')


def glow(cx, cy, rx, ry, color, t):
    return (f'<radialGradient id="h"><stop offset="0" stop-color="{color}" stop-opacity="{t["glow"]}"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#h)"/>')


def picture(path, x, y, size, height=None):
    kind = {".svg": "svg+xml", ".webp": "webp"}[path.suffix]
    return f'<image x="{x}" y="{y}" width="{size}" height="{height or size}" href="data:image/{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"/>'


def logo(name, x, y, size, fill):
    """One colour logo from its SVG paths, or the original picture when fill is None."""
    path = SRC / "logos" / f"{name}.svg"
    if fill is None:
        return picture(path, x, y, size)
    raw = path.read_text()
    box = float(re.search(r'viewBox="0 0 ([\d.]+)', raw)[1])
    paths = "".join(f'<path d="{d}"/>' for d in re.findall(r'<path[^>]*?\sd="([^"]+)"', raw))
    return f'<g transform="translate({x} {y}) scale({size / box:.4f})" fill="{fill}">{paths}</g>'


# Manrope Bold advance widths for ASCII 32 to 126, in thousandths of the font size
WIDTHS = [int(n) for n in """280 360 467 932 628 900 668 260 453 453 464 572 304 420 304 433 658 438 596 582 608 586 622 534 612 622 342 344 638 750 638 553
914 670 631 738 700 585 524 732 722 280 500 647 534 855 718 750 638 750 660 658 606 720 640 976 656 612 664 424 433 424 680 660
538 576 616 576 617 602 378 616 626 280 288 538 280 899 626 618 616 617 399 542 433 626 553 802 554 560 534 449 300 449 716""".split()]


def width(s, size):
    return sum(WIDTHS[ord(c) - 32] for c in s) * size / 1000


def day(d, year=False):
    d = dt.date.fromisoformat(d)
    return f"{d.day} {d.strftime('%b')}" + (f" {d.year}" if year else "")


# pictures

def header(t, mode, phone=False):
    # photo: hand-drawn copper traces lit from behind, CC0, commons.wikimedia.org/wiki/File:Technics_RS-M270x_hand-drawn_PCB_pattern.jpg
    W, H = (360, 226) if phone else (FULL, 214)
    x, y, size, line = (24, 56, 38, 17) if phone else (36, 107, 46, 19)
    px, py, pw, ph = (0, 90, W, H - 90) if phone else (330, 0, W - 330, H)
    end = 'x2="0" y2="1"' if phone else 'x2="1" y2="0"'
    defs = (f'<clipPath id="c"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="11.5"/></clipPath>'
            f'<linearGradient id="f" x1="0" y1="0" {end}><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".14" stop-color="#fff" stop-opacity=".07"/><stop offset=".36" stop-color="#fff" stop-opacity=".45"/><stop offset=".66" stop-color="#fff"/></linearGradient>'
            f'<mask id="m"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" fill="url(#f)"/></mask>')
    photo = picture(SRC / f"traces-{mode}.webp", px, py, pw, ph).replace("<image ", '<image preserveAspectRatio="xMaxYMid slice" ')
    b = frame(W, H, t, 12) + f'<g clip-path="url(#c)"><g class="in" mask="url(#m)">{photo}</g></g>'
    b += f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="none" stroke="{t["border"]}"/>'
    b += text(x, y, "Hi, I'm Daniele", size, t["ink"], 800, extra='letter-spacing="-.8"')
    b += (f'<text x="{x + 1}" y="{y + 1.7 * line:.0f}" font-size="{line}" font-weight="500" fill="{t["mute"]}">Dany to friends, '
          f'<tspan font-weight="700" fill="{t["title"]}">SuperKali</tspan> online</text>')
    css = ".in{animation:in 1.4s ease-out backwards}@keyframes in{from{opacity:0}}"
    return svg(W, H, "Hi, I'm Daniele. Dany to friends, SuperKali online", b, css, defs)


def link(t, icon, label, color):
    w = round(36 + width(label, 13.5) + 14)
    b = frame(w, 32, t, 8) + logo(icon, 12, 8, 16, color) + text(36, 21, label, 13.5, t["ink"], 700)
    return svg(w, 38, label, b)


def heading(t, label):
    w = round(width(label, 21) * 1.05) + 8
    return svg(w, 28, label, text(w / 2, 21, label, 21, t["ink"], 800, "middle"))


def board(t, slug, name, soc, phone=False):
    W, H, photo = (151, 142, 72) if phone else (162, 148, 78)
    b = frame(W, H - 6, t) + glow(W / 2, 50, 72, 46, VENDORS[soc.split()[0]], t) + picture(SRC / "boards" / f"{slug}.webp", 14, 12, W - 28, photo)
    b += text(W / 2, photo + 34, name, 12.5, t["ink"], 700, "middle")
    shared = slug in SHARED
    b += text(W / 2 - 8 * shared, photo + 51, soc, 11, t["mute"], 500, "middle")
    if shared:
        b += logo("oc-people", W / 2 - 8 + width(soc, 11) * .47 + 4, photo + 41, 12, t["blue"])
    return svg(W, H, f"{name}, {soc}" + ", co-maintained" * shared, b)


def note(t):
    label = "shared with other maintainers"
    w = round(width(label, 12.5)) + 28
    return svg(w, 22, label, logo("oc-people", 2, 4, 14, t["blue"]) + text(22, 15.5, label, 12.5, t["mute"]))


def patch(t, title, line, n, merged):
    W, H = CARD, 70
    icon, color, state = ("oc-git-merge", "purple", "mainline") if merged else ("oc-git-commit", "yellow", "linux-next")
    state = f"{n} in {state}"
    pill = width(state, 11.5) + 18
    b = frame(W, H - 6, t) + f'<circle cx="34" cy="32" r="15" fill="{t[color]}" fill-opacity=".15"/>' + logo(icon, 26, 24, 16, t[color]) + text(61, 27, title, 15, t["ink"], 700) + text(61, 47, line, 13, t["mute"])
    b += f'<rect x="{W - 20 - pill:.1f}" y="21" width="{pill:.1f}" height="22" rx="11" fill="{t[color]}" fill-opacity=".15"/>'
    b += text(f"{W - 20 - pill / 2:.1f}", 36, state, 11.5, t[color], 700, "middle")
    return svg(W, H, f"{title}: {line}, {state}", b)


def tool(t, icon, label, dark, light, mode):
    W, H = 88, 82
    fill = dark if mode == "dark" else light
    b = frame(W, H - 4, t) + glow(W / 2, 31, 34, 28, fill or "#2f8fc0", t) + logo(icon, W / 2 - 15, 16, 30, fill)
    return svg(W, H, label, b + text(W / 2, 65, label, 11.5, t["mute"], 500, "middle"))


def project(t, icon, name, line, value, unit, glyph, color):
    W, H = CARD, 80
    b = frame(W, H - 6, t) + picture(SRC / f"{icon}.webp", 20, 16, 42)
    b += text(78, 32, name, 15, t["title"], 700) + text(78, 52, line, 13, t["mute"])
    label = f"{value} {unit}"
    b += text(W - 20, 32, label, 13, t["ink"], 700, "end")
    if glyph:
        b += logo(glyph, W - 20 - width(label, 13) - 21, 20, 15, color)
    return svg(W, H, f"{name}: {line}, {label}", b)


def stats(t, d):
    W, H = CARD, 196
    rows = [("git-commit", "Commits in the last year", d["commits"], "blue"), ("git-merge", "Pull requests merged", d["merged"], "purple"),
            ("code-review", "Pull requests reviewed", d["reviews"], "green"), ("repo", "Repositories in the last year", d["repos"], "orange"),
            ("star", "Stars on my repositories", d["stars"], "yellow"), ("cpu", "Patches in mainline Linux", d["kernel"], "red")]
    b = frame(W, H - 6, t) + text(20, 33, "GitHub stats", 15, t["title"], 700)
    for i, (icon, label, value, color) in enumerate(rows):
        y = 60 + i * 23
        b += logo("oc-" + icon, 20, y - 12, 15, t[color]) + text(44, y, label, 13.5, t["ink"]) + text(W - 20, y, f"{value:,}", 13.5, t["ink"], 800, "end")
    return svg(W, H, "GitHub stats: " + ", ".join(f"{r[1]} {r[2]}" for r in rows), b)


def streak(t, days):
    W, H = CARD, 196
    today = dt.date.today().isoformat()
    line = sorted(d for d in days if d <= today)
    runs, run = [], []
    for d in line:
        if days[d]:
            run.append(d)
        elif d != today and run:
            runs.append(run)
            run = []
    best = max(runs + [run], key=len)
    peak = max(line, key=lambda d: days[d])
    first = next(d for d in line if days[d])
    total = sum(days[d] for d in line)
    cx, cy, r = W / 2, 94, 33
    b = frame(W, H - 6, t) + text(20, 33, "Contributions", 15, t["title"], 700)
    b += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["track"]}" stroke-width="6"/>'
    b += f'<circle class="ring" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["orange"]}" stroke-width="6" stroke-linecap="round" stroke-dasharray="{2 * math.pi * r:.1f} 400" transform="rotate(-90 {cx} {cy})"/>'
    b += f'<circle cx="{cx}" cy="{cy - r}" r="13" fill="{t["card"]}"/>' + logo("oc-flame", cx - 10, cy - r - 11, 20, t["orange"])
    b += text(cx, cy + 9, len(best), 25, t["ink"], 800, "middle") + text(cx, 151, "Days in a row", 13, t["orange"], 700, "middle") + text(cx, 170, f"until {day(best[-1], True)}", 12, t["mute"], 500, "middle")
    for x, value, label, note in ((74, f"{total:,}", "Total", f"since {day(first, True)[-4:]}"), (W - 74, days[peak], "Best day", f"on {day(peak, True)}")):
        b += text(x, cy + 9, value, 25, t["ink"], 800, "middle") + text(x, 151, label, 13, t["ink"], 700, "middle") + text(x, 170, note, 12, t["mute"], 500, "middle")
    b += "".join(f'<path d="M{x}.5 62V172" stroke="{t["border"]}"/>' for x in (138, 272))
    css = ".ring{animation:rg 1.4s cubic-bezier(.19,1,.22,1) backwards}@keyframes rg{from{stroke-dasharray:0 400}}"
    return svg(W, H, f"{total} contributions, longest streak {len(best)} days, best day {days[peak]} contributions", b, css)


def languages(t, langs):
    W, H = CARD, 196
    rows = sorted(((n, c, col) for n, (c, col) in langs.items()), key=lambda r: -r[1])
    rows = rows[:5] + ([("Other", sum(r[1] for r in rows[5:]), t["mute"])] if rows[5:] else [])
    total, cx, cy, r, at = sum(x[1] for x in rows), W - 98, 104, 50, 0.0
    full = 2 * math.pi * r
    b = frame(W, H - 6, t) + text(20, 33, "Languages by commits", 15, t["title"], 700)
    for i, (name, n, color) in enumerate(rows):
        part, y = n / total, 62 + i * 22
        b += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="18" stroke-dasharray="{max(1, full * part - 1.5):.2f} {full:.2f}" stroke-dashoffset="{-full * at:.2f}" transform="rotate(-90 {cx} {cy})"/>'
        b += f'<circle cx="26" cy="{y - 4.5}" r="6" fill="{color}"/>' + text(42, y, name, 13.5, t["ink"]) + text(212, y, f"{100 * part:.1f}%", 13.5, t["mute"], 500, "end")
        at += part
    return svg(W, H, "Languages by commits: " + ", ".join(f"{n} {100 * c / total:.0f}%" for n, c, _ in rows), b)


def quarters(t, prs):
    W, H = CARD, 196
    now = dt.date.today()
    keys = [(y, q) for y in range(SINCE, now.year + 1) for q in range(1, 5) if (y, q) <= (now.year, (now.month + 2) // 3)][-12:]
    val = {k: 0 for k in keys}
    for d in prs:
        k = (int(d[:4]), (int(d[5:7]) + 2) // 3)
        val[k] = val.get(k, 0) + 1
    top, base, room, step = max(val[k] for k in keys) or 1, 158, 86, (W - 40) / len(keys)
    b = frame(W, H - 6, t) + text(20, 33, "Merged pull requests by quarter", 15, t["title"], 700) + f'<path d="M20 {base}.5H{W - 20}" stroke="{t["border"]}"/>'
    for i, k in enumerate(keys):
        h, x, w = room * val[k] / top, 20 + i * step + 3, step - 6
        if h:
            r = min(4, h)
            b += f'<path class="b" style="animation-delay:{i * .05:.2f}s" d="M{x:.1f} {base}V{base - h + r:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}H{x + w - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}V{base}Z" fill="url(#p)"/>'
        b += text(f"{x + w / 2:.1f}", f"{base - h - 6:.1f}", val[k], 12, t["ink"], 700, "middle")
        if k[1] == 1:
            b += text(f"{x:.1f}", base + 18, k[0], 12, t["mute"])
    css = ".b{transform-origin:bottom;transform-box:fill-box;animation:gr .9s cubic-bezier(.19,1,.22,1) backwards}@keyframes gr{from{transform:scaleY(0)}}"
    defs = f'<linearGradient id="p" gradientUnits="userSpaceOnUse" x1="0" y1="{base - room}" x2="0" y2="{base}"><stop offset="0" stop-color="{t["purple"]}"/><stop offset="1" stop-color="{t["purple"]}" stop-opacity=".55"/></linearGradient>'
    return svg(W, H, "Merged pull requests by quarter", b, css, defs)



def main():
    d, p, merged = load(), load_projects(), load_patches()
    save = lambda name, s: (OUT / f"{name}.svg").write_text(s)
    for mode, t in THEMES.items():
        save(f"header-{mode}", header(t, mode))
        save(f"header-phone-{mode}", header(t, mode, phone=True))
        for icon, label, dark, light in LINKS:
            save(f"link-{icon}-{mode}", link(t, icon, label, dark if mode == "dark" else light))
        for slug, label in HEADINGS:
            save(f"title-{slug}-{mode}", heading(t, label))
        save(f"note-shared-{mode}", note(t))
        for slug, name, soc in BOARDS:
            save(f"board-{slug}-{mode}", board(t, slug, name, soc))
            save(f"board-{slug}-phone-{mode}", board(t, slug, name, soc, phone=True))
        for slug, title, line, n, _ in PATCHES:
            save(f"patch-{slug}-{mode}", patch(t, title, line, n, merged[slug]))
        for icon, label, dark, light in TOOLS:
            save(f"tool-{icon}-{mode}", tool(t, icon, label, dark, light, mode))
        save(f"project-imager-{mode}", project(t, "armbian-imager", "Armbian Imager", "The official app to flash Armbian images", p["imager"], "stars", "oc-star", t["yellow"]))
        save(f"project-bananawrt-{mode}", project(t, "bananawrt", "BananaWRT", "OpenWrt for the Banana Pi R3 Mini, with 5G", p["bananawrt"], "stars", "oc-star", t["yellow"]))
        save(f"project-mirror-{mode}", project(t, "armbian-mirror", "Armbian mirror, Italy", "I run the server and its network", p["mirror"], "TB of traffic", None, None))
        save(f"project-net-tools-{mode}", project(t, "net-tools", "NetworkTools", "Ping, DNS, whois, port and TLS checks", 8, "tools", None, None))
        save(f"stats-{mode}", stats(t, d))
        save(f"streak-{mode}", streak(t, d["days"]))
        save(f"languages-{mode}", languages(t, d["langs"]))
        save(f"quarters-{mode}", quarters(t, d["prs"]))


if __name__ == "__main__":
    main()
