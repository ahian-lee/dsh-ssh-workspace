#!/usr/bin/env python3
"""Generate a hand-drawn (xkcd-style) cumulative GitHub Release download chart SVG.

Zero third-party dependencies. Reads current release counts via GitHub REST API,
updates assets/downloads-history.json, and renders assets/downloads-xkcd.svg.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import sys
import urllib.request


def fetch_releases(repo: str) -> list[dict]:
    url = f"https://api.github.com/repos/{repo}/releases?per_page=100"
    headers = {
        "User-Agent": "dsh-plugin-downloads-chart",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_total(releases: list[dict]) -> int:
    total = 0
    for r in releases:
        if r.get("draft"):
            continue
        for a in r.get("assets") or []:
            total += int(a.get("download_count") or 0)
    return total


def build_seed_points(releases: list[dict]) -> list[dict]:
    """Build honest cumulative milestone points from published release dates."""
    valid = [r for r in releases if not r.get("draft") and r.get("published_at")]
    valid.sort(key=lambda r: r["published_at"])
    points: list[dict] = []
    running = 0
    for r in valid:
        count = sum(int(a.get("download_count") or 0) for a in (r.get("assets") or []))
        running += count
        date = r["published_at"][:10]
        tag = r.get("tag_name") or ""
        if points and points[-1]["date"] == date:
            points[-1]["total"] = running
            points[-1]["label"] = tag
        else:
            points.append({"date": date, "total": running, "label": tag})
    return points


def smooth_ticks(max_val: int, target: int = 4) -> list[int]:
    if max_val <= 10:
        return [0, 5, 10]
    raw_step = max_val / target
    mag = 10 ** (len(str(int(raw_step))) - 1)
    for mult in (1, 2, 2.5, 5, 10):
        step = int(mag * mult)
        if step <= 0:
            continue
        if max_val / step <= target + 1:
            ticks = []
            v = 0
            while v < max_val:
                ticks.append(v)
                v += step
            ticks.append(v)
            return ticks
    return [0, max_val]


def format_num(n: int) -> str:
    if n >= 1000:
        return f"{n:,}"
    return str(n)


def render_svg(
    title: str,
    repo: str,
    points: list[dict],
    accent: str,
    fill_color: str,
) -> str:
    width, height = 820, 410
    ml, mr, mt, mb = 78, 42, 74, 62
    pw = width - ml - mr
    ph = height - mt - mb

    if not points:
        points = [{"date": dt.date.today().isoformat(), "total": 0, "label": "init"}]

    dates = [dt.date.fromisoformat(p["date"]) for p in points]
    d_min = dates[0]
    d_max = dates[-1]
    span_days = max(1, (d_max - d_min).days)

    max_y = max(p["total"] for p in points)
    y_ticks = smooth_ticks(int(max_y * 1.12) if max_y > 0 else 10, target=4)
    y_top = max(y_ticks[-1], 10)

    def x_of(d: dt.date) -> float:
        if len(points) == 1:
            return ml + pw / 2
        return ml + ((d - d_min).days / span_days) * pw

    def y_of(v: float) -> float:
        return mt + ph - (v / y_top) * ph

    coords = [(x_of(d), y_of(p["total"]), p) for d, p in zip(dates, points)]

    # Build smooth-ish polyline + soft area fill
    line_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
    area_d = (
        f"M {coords[0][0]:.1f},{mt + ph:.1f} "
        + " ".join(f"L {x:.1f},{y:.1f}" for x, y, _ in coords)
        + f" L {coords[-1][0]:.1f},{mt + ph:.1f} Z"
    )

    # Grid lines & Y labels
    grid_parts = []
    for tick in y_ticks:
        yy = y_of(tick)
        grid_parts.append(
            f'<line x1="{ml}" y1="{yy:.1f}" x2="{ml + pw}" y2="{yy:.1f}" '
            f'class="grid" stroke-dasharray="6,6" />'
        )
        grid_parts.append(
            f'<text x="{ml - 12}" y="{yy + 5:.1f}" text-anchor="end" class="tick">{format_num(tick)}</text>'
        )

    # X labels (up to 6 evenly spaced)
    x_label_indices = sorted(
        set(
            [0, len(points) - 1]
            + [round(i * (len(points) - 1) / min(4, max(1, len(points) - 1))) for i in range(1, min(4, max(1, len(points) - 1)))]
        )
    )
    x_parts = []
    last_x = -999.0
    for idx in x_label_indices:
        xx = coords[idx][0]
        if xx - last_x < 78 and idx != len(points) - 1:
            continue
        last_x = xx
        d_str = dates[idx].strftime("%b %d")
        x_parts.append(
            f'<text x="{xx:.1f}" y="{mt + ph + 26}" text-anchor="middle" class="tick">{d_str}</text>'
        )

    # Dots & select version callouts (avoid overlapping labels)
    dot_parts = []
    label_boxes: list[tuple[float, float]] = []
    for i, (x, y, p) in enumerate(coords):
        dot_parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.2" class="dot" stroke="{accent}" />'
        )
        lbl = p.get("label") or ""
        if lbl and (i == 0 or i == len(coords) - 1 or (i > 0 and p["total"] - coords[i - 1][2]["total"] >= y_top * 0.08)):
            ly = y - 13 if y - 18 > mt else y + 20
            lx = x
            if lx > ml + pw - 28:
                lx = ml + pw - 28
            if lx < ml + 22:
                lx = ml + 22
            if any(abs(lx - bx) < 52 and abs(ly - by) < 18 for bx, by in label_boxes):
                continue
            label_boxes.append((lx, ly))
            text_lbl = f"{lbl} ({format_num(p['total'])})" if i == len(coords) - 1 else lbl
            dot_parts.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" class="tag">{html.escape(text_lbl)}</text>'
            )

    total = points[-1]["total"]
    updated = points[-1]["date"]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{html.escape(title)} download curve">
  <style>
    :root {{
      --bg: #ffffff;
      --fg: #1f2328;
      --muted: #59636e;
      --axis: #24292f;
      --grid: #d8dee4;
      --card-border: #d0d7de;
      --dot-bg: #ffffff;
      --fill-opacity: 0.22;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0d1117;
        --fg: #e6edf3;
        --muted: #9198a1;
        --axis: #c9d1d9;
        --grid: #30363d;
        --card-border: #30363d;
        --dot-bg: #0d1117;
        --fill-opacity: 0.16;
      }}
    }}
    .font {{ font-family: "Virgil", "Comic Sans MS", "Segoe Print", "Bradley Hand", "Chalkboard SE", cursive, sans-serif; }}
    .card {{ fill: var(--bg); stroke: var(--card-border); stroke-width: 1.5; }}
    .title {{ fill: var(--fg); font-size: 21px; font-weight: 700; }}
    .sub {{ fill: var(--muted); font-size: 12.5px; }}
    .badge-num {{ fill: {accent}; font-size: 24px; font-weight: 700; }}
    .tick {{ fill: var(--muted); font-size: 12.5px; }}
    .tag {{ fill: var(--fg); font-size: 11.5px; font-weight: 600; }}
    .axis {{ stroke: var(--axis); stroke-width: 2.2; stroke-linecap: round; fill: none; }}
    .grid {{ stroke: var(--grid); stroke-width: 1.1; }}
    .dot {{ fill: var(--dot-bg); stroke-width: 2.6; }}
    .area {{ fill: {fill_color}; fill-opacity: var(--fill-opacity); stroke: none; }}
    .curve {{ fill: none; stroke: {accent}; stroke-width: 3.3; stroke-linecap: round; stroke-linejoin: round; }}
    .foot {{ fill: var(--muted); font-size: 11px; }}
  </style>
  <defs>
    <filter id="sketch" x="-3%" y="-3%" width="106%" height="106%">
      <feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="7" result="noise" />
      <feDisplacementMap in="SourceGraphic" in2="noise" scale="2.1" xChannelSelector="R" yChannelSelector="G" />
    </filter>
    <filter id="sketch-soft" x="-2%" y="-2%" width="104%" height="104%">
      <feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="2" seed="3" result="noise" />
      <feDisplacementMap in="SourceGraphic" in2="noise" scale="1.2" xChannelSelector="R" yChannelSelector="G" />
    </filter>
  </defs>

  <rect x="6" y="6" width="{width - 12}" height="{height - 12}" rx="14" class="card" filter="url(#sketch-soft)" />

  <text x="{ml}" y="38" class="font title">{html.escape(title)} — Release Downloads</text>
  <text x="{ml}" y="58" class="font sub">{html.escape(repo)} · cumulative GitHub Release .tgz downloads</text>
  <text x="{width - mr}" y="42" text-anchor="end" class="font badge-num">{format_num(total)}</text>
  <text x="{width - mr}" y="58" text-anchor="end" class="font sub">total downloads</text>

  <g filter="url(#sketch-soft)">
    {"".join(grid_parts)}
    <path d="{area_d}" class="area" />
  </g>

  <g filter="url(#sketch)">
    <polyline points="{ml},{mt} {ml},{mt + ph} {ml + pw},{mt + ph}" class="axis" />
    <path d="{line_d}" class="curve" />
  </g>

  <g class="font">
    {"".join(x_parts)}
    {"".join(dot_parts)}
  </g>

  <text x="{ml}" y="{height - 18}" class="font foot">Updated {updated} · auto-tracked daily via GitHub Actions (milestones seeded from release dates)</text>
  <text x="{width - mr}" y="{height - 18}" text-anchor="end" class="font foot">hand-drawn SVG</text>
</svg>
'''


def main() -> int:
    if len(sys.argv) < 5:
        print("usage: update-downloads-chart.py <owner/repo> <title> <accent> <fill>", file=sys.stderr)
        return 2
    repo, title, accent, fill_color = sys.argv[1:5]
    root = pathlib.Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    hist_path = assets / "downloads-history.json"
    svg_path = assets / "downloads-xkcd.svg"

    releases = fetch_releases(repo)
    live_total = compute_total(releases)
    today = dt.date.today().isoformat()

    if hist_path.exists():
        data = json.loads(hist_path.read_text(encoding="utf-8"))
        points = list(data.get("points") or [])
    else:
        points = build_seed_points(releases)

    if points and points[-1]["date"] == today:
        points[-1]["total"] = live_total
    elif not points or points[-1]["total"] != live_total or points[-1]["date"] < today:
        latest_tag = next(
            (r.get("tag_name", "") for r in sorted(releases, key=lambda x: x.get("published_at") or "", reverse=True) if not r.get("draft")),
            "",
        )
        points.append({"date": today, "total": live_total, "label": "" if any(p.get("label") == latest_tag for p in points) else latest_tag})

    hist_path.write_text(
        json.dumps({"repo": repo, "updated": today, "total": live_total, "points": points}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    svg_path.write_text(render_svg(title, repo, points, accent, fill_color), encoding="utf-8")
    print(f"ok: {repo} total={live_total} points={len(points)} -> {svg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
