#!/usr/bin/env python3
"""
render_zine.py — generate docs/zine.svg from a GraphQL contribution dump.

Input JSON (scripts/zine_fetch.sh produces this):
    {
      "user": { "createdAt": "2024-04-01T..." },
      "calendar": { ... contributionCalendar weeks[] ... },
      "totals":  { "commits": 4686, "prs": 51, "issues": 2, "repos": 11 },
      "stars":   94
    }

All numbers in the card are derived from this JSON — no hardcoded constants.
Run from repo root: python3 scripts/render_zine.py out/zine.json > docs/zine.svg
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from calculate_rank import calculate_rank

CAL_X = 150
CAL_Y = 590
CELL = 17         # larger, more legible calendar cells
DOT = 12          # square inside the stride
WEEKS = 53        # exactly 53 weeks shown
DAYS_PER_WEEK = 7


def n_with_thousands(n: int) -> str:
    return f"{n:,}"


def text_width(s: str, size: float, tracking: float = 0.0) -> float:
    """Approximate rendered width of Arial Bold text (advance widths in em).

    Used only to size the highlighter swipes behind numbers, so an estimate
    within a few pixels is fine; the swipe is deliberately wider than the text.
    """
    digit = 0.556
    narrow = {",": 0.278, ".": 0.278, " ": 0.278}
    w = sum(narrow.get(ch, digit) for ch in s) * size
    return w + tracking * max(len(s) - 1, 0)


def highlighter(x: float, baseline: float, text: str, size: float,
                tracking: float = 0.0, angle: float = -1.6) -> str:
    """A translucent marker swipe behind a number, slightly rotated like a
    hand-drawn highlight. Must be emitted before the text it sits behind."""
    w = text_width(text, size, tracking) + 30
    h = size * 0.78
    y = baseline - size * 0.70
    cx, cy = x + w / 2 - 15, y + h / 2
    return (
        f'<rect x="{x - 15:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" '
        f'fill="#2457c5" opacity="0.16" '
        f'transform="rotate({angle} {cx:.0f} {cy:.0f})"/>'
    )


def months_row(weeks: list[dict]) -> str:
    """Place a 3-letter month label at the first week whose day-1 is in a new month."""
    parts: list[str] = []
    seen: set[str] = set()
    for wi, w in enumerate(weeks):
        days = w["contributionDays"]
        if not days:
            continue
        first = dt.date.fromisoformat(days[0]["date"])
        last = dt.date.fromisoformat(days[-1]["date"])
        # Only label a week if its first day belongs to a month not yet labeled,
        # and the first day is a Sunday so we are at the start of a calendar column.
        if days[0]["date"][-2:] == "01" or first.month not in seen:
            if first.month not in seen:
                x = CAL_X + wi * CELL
                y = CAL_Y - 6
                parts.append(
                    f'<text x="{x}" y="{y}">{first.strftime("%b").upper()}</text>'
                )
                seen.add(first.month)
    return (
        '<g font-family="Arial,sans-serif" font-size="11" fill="#1f2937" opacity="0.75">'
        + "".join(parts)
        + "</g>"
    )


def heatmap(weeks: list[dict]) -> str:
    """Render one rect per day at the same x/y geometry as the approved card."""
    out: list[str] = []
    for wi, w in enumerate(weeks[:WEEKS]):
        x = CAL_X + wi * CELL
        days = w["contributionDays"][:DAYS_PER_WEEK]
        for di, day in enumerate(days):
            y = CAL_Y + di * CELL
            color = day.get("color") or "#ebedf0"
            out.append(
                f'<rect x="{x}" y="{y}" width="{DOT}" height="{DOT}" '
                f'rx="1.5" fill="{color}"/>'
            )
    return "".join(out)


def streak(weeks: list[dict]) -> tuple[int, int]:
    """Return (current_streak_ending_today, longest_streak_in_window)."""
    flat = []
    for w in weeks:
        for d in w["contributionDays"]:
            flat.append((dt.date.fromisoformat(d["date"]), d["contributionCount"]))
    flat.sort()
    today = flat[-1][0]
    # current streak: count consecutive non-zero days ending today
    cur = 0
    for d, c in reversed(flat):
        if d > today:
            continue
        if c > 0:
            cur += 1
        else:
            break
    # longest streak
    best, run = 0, 0
    prev = None
    for d, c in flat:
        if c > 0 and (prev is None or (d - prev).days == 1):
            run += 1
            best = max(best, run)
        else:
            run = c if c > 0 else 0
        prev = d
    return cur, best


def peak(weeks: list[dict]) -> tuple[dt.date, int, int]:
    """Return (peak_date, peak_count, active_days_count)."""
    peak_day, peak_n = None, 0
    active = 0
    for w in weeks:
        for d in w["contributionDays"]:
            if d["contributionCount"] > peak_n:
                peak_n = d["contributionCount"]
                peak_day = dt.date.fromisoformat(d["date"])
            if d["contributionCount"] > 0:
                active += 1
    return peak_day, peak_n, active


def member_since(created_at: str) -> str:
    d = dt.datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
    return d.strftime("%b %Y")


def range_label(weeks: list[dict]) -> str:
    flat = sorted(
        dt.date.fromisoformat(d["date"])
        for w in weeks
        for d in w["contributionDays"]
    )
    a, b = flat[0], flat[-1]
    return f"{a.strftime('%b %Y')} – {b.strftime('%b %Y')}"


def main() -> int:
    data = json.loads(sys.stdin.read())
    user = data["user"]
    cal = data["calendar"]
    weeks = cal["weeks"]
    totals = data["totals"]
    stars = data["stars"]
    followers = data["followers"]

    cur, best = streak(weeks)
    pd, pn, active = peak(weeks)
    since = member_since(user["createdAt"])
    rng = range_label(weeks)

    total = cal.get("totalContributions") or sum(
        d["contributionCount"]
        for w in weeks
        for d in w["contributionDays"]
    )

    rank = calculate_rank(
        all_commits=True,
        commits=totals["commits"],
        prs=totals["prs"],
        issues=totals["issues"],
        reviews=totals["reviews"],
        stars=stars,
        followers=followers,
        repos=totals["repos"],
    )

    # A single editorial grid: identity + grade, a unified metrics strip, then
    # a full-width contribution calendar. Keep all data sourced from the payload.
    left = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800">'
        '<rect width="1200" height="800" fill="#f4f7ff"/>'
        '<rect width="1200" height="8" fill="#2457c5"/>'
        '<text x="60" y="66" font-family="Courier New,monospace" font-size="15" font-weight="700" letter-spacing="4" fill="#53627d">ZINE  /  GITHUB PROFILE</text>'
        '<text x="60" y="164" font-family="Arial,sans-serif" font-size="78" font-weight="700" letter-spacing="-3" fill="#14213d">lingion</text>'
        f'<text x="64" y="202" font-family="Arial,sans-serif" font-size="17" fill="#53627d">Harbin, China  ·  lingion.is-a.dev  ·  Member since {since}</text>'
        + highlighter(60, 306, n_with_thousands(total), 88, tracking=-3)
        + f'<text x="60" y="306" font-family="Arial,sans-serif" font-size="88" font-weight="700" letter-spacing="-3" fill="#2457c5">{n_with_thousands(total)}</text>'
        '<text x="66" y="338" font-family="Arial,sans-serif" font-size="14" font-weight="700" letter-spacing="2" fill="#53627d">CONTRIBUTIONS IN THE LAST 12 MONTHS</text>'
        f'<text x="66" y="362" font-family="Arial,sans-serif" font-size="14" fill="#71809a">{rng}</text>'
        # grade slip: a torn-off zine ticket, ink outline instead of a soft
        # rounded panel; the grade letter gets the same marker treatment as
        # the big contribution number so the two read as one hand.
        '<rect x="820" y="54" width="320" height="300" fill="#e4ecff" stroke="#14213d" stroke-width="2"/>'
        '<line x1="820" y1="112" x2="1140" y2="112" stroke="#14213d" stroke-width="1.5" stroke-dasharray="2 6" stroke-linecap="round"/>'
        '<text x="854" y="94" font-family="Courier New,monospace" font-size="14" font-weight="700" letter-spacing="3" fill="#53627d">ACTIVITY GRADE</text>'
        + highlighter(850, 218, rank["level"], 116, tracking=-5, angle=-2.2)
        + f'<text x="850" y="218" font-family="Arial,sans-serif" font-size="116" font-weight="800" letter-spacing="-5" fill="#2457c5">{rank["level"]}</text>'
        f'<text x="856" y="252" font-family="Arial,sans-serif" font-size="16" font-weight="700" fill="#2457c5">TOP {rank["percentile"]:.1f}%  ·  LIFETIME</text>'
        '<line x1="854" y1="274" x2="1106" y2="274" stroke="#14213d" stroke-width="1.5" stroke-dasharray="2 6" stroke-linecap="round"/>'
        f'<text x="858" y="322" font-family="Arial,sans-serif" font-size="36" font-weight="700" fill="#14213d">{cur}</text>'
        '<text x="858" y="340" font-family="Arial,sans-serif" font-size="11" font-weight="700" letter-spacing="1" fill="#71809a">CURRENT DAYS</text>'
        f'<text x="1000" y="322" font-family="Arial,sans-serif" font-size="36" font-weight="700" fill="#14213d">{best}</text>'
        '<text x="1000" y="340" font-family="Arial,sans-serif" font-size="11" font-weight="700" letter-spacing="1" fill="#71809a">LONGEST DAYS</text>'
    )

    # Metrics as a printed ledger, not five SaaS cards: one ink rule above,
    # plain label over value per column, hairline dashed separators between
    # columns — the same dotted-leader vocabulary as the grade slip.
    metric_specs = [
        ("REPOSITORY STARS", stars),
        ("COMMITS · LIFETIME", n_with_thousands(totals["commits"])),
        ("PULL REQUESTS", n_with_thousands(totals["prs"])),
        ("ISSUES OPENED", n_with_thousands(totals["issues"])),
        ("PR REVIEWS", n_with_thousands(totals["reviews"])),
    ]
    metric_parts = [
        '<g>'
        '<line x1="60" y1="394" x2="1140" y2="394" stroke="#14213d" stroke-width="2"/>'
    ]
    for i, (label, value) in enumerate(metric_specs):
        x = 60 + i * 220
        if i:
            metric_parts.append(
                f'<line x1="{x - 16}" y1="410" x2="{x - 16}" y2="486" '
                'stroke="#53627d" stroke-width="1" stroke-dasharray="2 5" '
                'stroke-linecap="round" opacity="0.55"/>'
            )
        metric_parts.append(
            f'<text x="{x}" y="428" font-family="Courier New,monospace" font-size="12" font-weight="700" letter-spacing="1" fill="#53627d">{label}</text>'
            f'<text x="{x}" y="474" font-family="Arial,sans-serif" font-size="36" font-weight="700" fill="#2457c5">{value}</text>'
        )
    metric_parts.append('</g>')
    metrics = ''.join(metric_parts)

    right = (
        '<text x="60" y="548" font-family="Courier New,monospace" font-size="15" font-weight="700" letter-spacing="3" fill="#53627d">CONTRIBUTION CALENDAR</text>'
        f'<text x="1140" y="548" font-family="Arial,sans-serif" font-size="13" fill="#71809a" text-anchor="end">{rng}</text>'
    )

    legend = (
        '<g font-family="Arial,sans-serif" font-size="12" fill="#71809a">'
        '<text x="920" y="746">Less</text>'
        '<text x="1085" y="746">More</text>'
        '</g>'
        '<g>'
        '<rect x="955" y="735" width="13" height="13" rx="3" fill="#ebedf0"/>'
        '<rect x="979" y="735" width="13" height="13" rx="3" fill="#9be9a8"/>'
        '<rect x="1003" y="735" width="13" height="13" rx="3" fill="#40c463"/>'
        '<rect x="1027" y="735" width="13" height="13" rx="3" fill="#30a14e"/>'
        '<rect x="1051" y="735" width="13" height="13" rx="3" fill="#216e39"/>'
        '</g>'
    )

    foot = (
        f'<text x="60" y="778" font-family="Arial,sans-serif" font-size="11" fill="#8a96aa">PUBLIC REPOSITORIES ONLY  ·  FOLLOWERS {followers}  ·  PEAK {pd.strftime("%b %-d, %Y").upper()}: {pn}  ·  {active} ACTIVE DAYS</text>'
        '</svg>'
    )

    out = left + metrics + right + months_row(weeks) + heatmap(weeks) + legend + foot
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
