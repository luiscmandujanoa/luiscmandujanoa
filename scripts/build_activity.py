"""Build the activity panel for the profile README.

Reads the contribution calendar from the GitHub API and writes two SVG files
(dark and light). It uses only the Python standard library.

Usage:
    python scripts/build_activity.py                  # real data, needs GITHUB_TOKEN and GITHUB_USER
    python scripts/build_activity.py --sample FOLDER  # random data, only to check the design
"""
import json
import os
import random
import sys
import urllib.request
from collections import OrderedDict
from datetime import date, timedelta
from pathlib import Path

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "page": "#0d1117", "card": "#161b22", "border": "#30363d",
        "text": "#f0f6fc", "muted": "#9198a1", "accent": "#3fb950", "bar": "#238636",
        "levels": ["#21262d", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
    "light": {
        "page": "#ffffff", "card": "#f6f8fa", "border": "#d1d9e0",
        "text": "#1f2328", "muted": "#59636e", "accent": "#1a7f37", "bar": "#4ac26b",
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
}
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"
WIDTH, HEIGHT = 880, 506


def fetch_days(user, token):
    """Return a sorted list of (date, contributions)."""
    body = json.dumps({"query": QUERY, "variables": {"login": user}}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"Bearer {token}", "User-Agent": "profile-activity"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise SystemExit(f"GitHub API error: {payload['errors']}")
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return sorted(
        (date.fromisoformat(d["date"]), d["contributionCount"])
        for week in weeks for d in week["contributionDays"]
    )


def sample_days():
    rng = random.Random(7)
    today = date.today()
    start = today - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    return [
        (start + timedelta(days=i), rng.choice([0, 0, 0, 1, 2, 3, 5, 8]))
        for i in range((today - start).days + 1)
    ]


def summarize(days):
    counts = [n for _, n in days]
    active = sum(1 for n in counts if n)
    longest = run = 0
    for n in counts:
        run = run + 1 if n else 0
        longest = max(longest, run)
    # A day that is not finished yet does not break the current streak.
    recent = counts[:-1] if counts[-1] == 0 else counts
    current = 0
    for n in reversed(recent):
        if not n:
            break
        current += 1
    months = OrderedDict()
    for day, n in days:
        key = (day.year, day.month)
        months[key] = months.get(key, 0) + n
    best_day, best_count = max(days, key=lambda item: item[1])
    return {
        "total": sum(counts), "active": active, "days": len(days),
        "longest": longest, "current": current,
        "best_day": best_day, "best_count": best_count,
        "average": sum(counts) / active if active else 0,
        "months": list(months.items())[-12:],
    }


def level(n, top):
    """Color level from 0 (none) to 4 (close to the best day)."""
    return 0 if n == 0 else min(4, 1 + int(4 * (n - 1) / max(top, 4)))


def plural(n, word):
    return word if n == 1 else word + "s"


def render(days, theme):
    c = THEMES[theme]
    s = summarize(days)
    out = []

    def text(x, y, value, size=13, color="muted", weight=400, anchor="start"):
        out.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
            f'fill="{c[color]}" text-anchor="{anchor}">{value}</text>'
        )

    def box(x, y, w, h, fill, radius=6, stroke=None):
        line = f' stroke="{stroke}"' if stroke else ""
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{radius}" fill="{fill}"{line}/>'
        )

    label = (f"GitHub activity in the last year: {s['total']} contributions "
             f"on {s['active']} active days")
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" role="img" aria-label="{label}" '
        f'font-family="{FONT}">'
    )
    box(0.5, 0.5, WIDTH - 1, HEIGHT - 1, c["page"], 10, c["border"])
    text(24, 36, "SELECT day, contributions FROM github_activity;", 15, "text", 600)

    # Heatmap: one column per week, Sunday first
    left, top, step, size = 60, 78, 15.1, 12
    first = days[0][0]
    last_label = -10
    for day, n in days:
        index = (day - first).days
        week, row = divmod(index, 7)
        x = left + week * step
        if day.day <= 7 and row == 0 and week - last_label > 2 and week < 52:
            text(x, top - 10, day.strftime("%b"))
            last_label = week
        out.append(
            f'<rect x="{x:.1f}" y="{top + row * step:.1f}" width="{size}" height="{size}" '
            f'rx="2.5" fill="{c["levels"][level(n, s["best_count"])]}"/>'
        )
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        text(24, top + row * step + 10.5, name)

    # Number cards
    if s["current"]:
        streak = ("current streak", s["current"], plural(s["current"], "day"))
    else:
        (_, month), n = max(s["months"], key=lambda item: item[1])
        streak = ("best month", n, date(2000, month, 1).strftime("in %B"))
    best = f"on {s['best_day']:%b} {s['best_day'].day}" if s["best_count"] else "no data yet"
    cards = [
        ("contributions", f"{s['total']:,}", "in the last year"),
        ("active days", s["active"], f"{s['active'] / s['days']:.0%} of the year"),
        streak,
        ("longest streak", s["longest"], plural(s["longest"], "day")),
        ("best day", s["best_count"], best),
        ("average", f"{s['average']:.1f}", "per active day"),
    ]
    card_w, card_h, gap = 154, 92, 10
    for i, (name, value, note) in enumerate(cards):
        x = 24 + (i % 2) * (card_w + gap)
        y = 200 + (i // 2) * (card_h + gap - 3)
        box(x, y, card_w, card_h, c["card"], 6, c["border"])
        text(x + 14, y + 23, name)
        text(x + 14, y + 55, value, 27, "accent" if i == 0 else "text", 700)
        text(x + 14, y + 78, note, 12)

    # Contributions per month
    px, py, pw, ph = 352, 200, 504, 290
    box(px, py, pw, ph, c["card"], 6, c["border"])
    text(px + 16, py + 25, "contributions per month")
    peak = max((n for _, n in s["months"]), default=0) or 1
    base, room = py + ph - 34, ph - 100
    slot = (pw - 32) / len(s["months"])
    for i, ((_, month), n) in enumerate(s["months"]):
        height = room * n / peak
        middle = px + 16 + slot * (i + 0.5)
        if n:
            box(middle - 12, base - height, 24, height, c["accent" if n == peak else "bar"], 3)
        text(middle, base - height - 7, n, 12, "text" if n == peak else "muted", 400, "middle")
        text(middle, base + 20, date(2000, month, 1).strftime("%b"), 12, "muted", 400, "middle")
    out.append(f'<path d="M{px + 16} {base + .5}H{px + pw - 16}" stroke="{c["border"]}"/>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    if "--sample" in sys.argv:
        folder, days = Path(sys.argv[sys.argv.index("--sample") + 1]), sample_days()
    else:
        folder = Path(__file__).resolve().parent.parent / "assets"
        days = fetch_days(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    folder.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (folder / f"activity-{theme}.svg").write_text(render(days, theme), encoding="utf-8")


if __name__ == "__main__":
    main()
