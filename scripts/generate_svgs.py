"""Generate Greek pottery / Spartan red-figure SVG assets from live profile data.

Zero third-party dependencies (Python 3.11+ stdlib only).
- Fetches GitHub stats via GraphQL (when GITHUB_TOKEN is available, e.g. in
  GitHub Actions) and public REST.
- Fetches LeetCode solved counts via LeetCode's public GraphQL endpoint.
- Falls back to the last synced snapshot in data/stats.json when run locally
  without a GitHub token, so real contribution data is never replaced by fake waves.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "profile.json"
STATS_CACHE_PATH = ROOT / "data" / "stats.json"
ASSETS_DIR = ROOT / "assets"

# Attic red-figure pottery palette (matte, restrained, readable on dark & light GitHub)
PALETTE = {
    "slip": "#1a1310",          # deep black-glaze background
    "slip_warm": "#241a15",     # subtle kiln panel fill
    "rim": "#5c4434",           # bronze vessel border
    "umber": "#3d2f27",         # quiet resting rule / zero-week stub
    "ochre": "#a88f76",         # muted clay secondary text
    "cream": "#efe1c8",         # warm parchment primary text
    "clay": "#c86d44",          # fired Attic terracotta
    "clay_bright": "#e08754",   # highlight red-figure clay
    "bronze": "#b58b5b",        # aged shield rim bronze
}


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any] | list[Any]:
    req_headers = {
        "User-Agent": "Kratos7heSpartanRage-Profile-Generator/2.0",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_cached_stats() -> dict[str, Any]:
    if STATS_CACHE_PATH.exists():
        try:
            return json.loads(STATS_CACHE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {
        "updated_at": dt.date.today().isoformat(),
        "github_source": "empty",
        "public_repos": 0,
        "followers": 0,
        "contributions_year": 0,
        "weekly_series": [0] * 52,
        "leetcode_solved": 0,
        "leetcode_easy": 0,
        "leetcode_medium": 0,
        "leetcode_hard": 0,
    }


def fetch_github_stats(username: str, stats: dict[str, Any]) -> dict[str, Any]:
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    gh_headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    if token:
        gh_headers["Authorization"] = f"Bearer {token}"

    try:
        user = _http_json(f"https://api.github.com/users/{username}", headers=gh_headers)
        if isinstance(user, dict):
            stats["public_repos"] = int(user.get("public_repos", stats["public_repos"]))
            stats["followers"] = int(user.get("followers", stats["followers"]))
            stats["github_source"] = "github_rest"
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    if token:
        query = """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
                  firstDay
                  contributionDays {
                    contributionCount
                  }
                }
              }
            }
          }
        }
        """
        try:
            gql = _http_json(
                "https://api.github.com/graphql",
                method="POST",
                payload={"query": query, "variables": {"login": username}},
                headers=gh_headers,
            )
            if isinstance(gql, dict):
                cal = (
                    gql.get("data", {})
                    .get("user", {})
                    .get("contributionsCollection", {})
                    .get("contributionCalendar", {})
                )
                weeks = cal.get("weeks", [])
                if weeks:
                    weekly = [
                        sum(int(d.get("contributionCount", 0)) for d in w.get("contributionDays", []))
                        for w in weeks
                    ]
                    stats["weekly_series"] = weekly
                    stats["contributions_year"] = int(cal.get("totalContributions", sum(weekly)))
                    stats["github_source"] = "github_graphql"
                    last_day = weeks[-1].get("firstDay")
                    if last_day:
                        stats["updated_at"] = str(last_day)
        except (urllib.error.URLError, TimeoutError, ValueError):
            pass

    return stats


def fetch_leetcode_stats(lc_username: str, stats: dict[str, Any]) -> dict[str, Any]:
    if not lc_username:
        return stats
    query = """
    query($username: String!) {
      matchedUser(username: $username) {
        submitStatsGlobal {
          acSubmissionNum {
            difficulty
            count
          }
        }
      }
    }
    """
    try:
        res = _http_json(
            "https://leetcode.com/graphql",
            method="POST",
            payload={"query": query, "variables": {"username": lc_username}},
            headers={"Referer": f"https://leetcode.com/u/{lc_username}/"},
        )
        if isinstance(res, dict):
            rows = (
                res.get("data", {})
                .get("matchedUser", {})
                .get("submitStatsGlobal", {})
                .get("acSubmissionNum", [])
            )
            by_diff = {str(r.get("difficulty", "")): int(r.get("count", 0)) for r in rows}
            if "All" in by_diff:
                stats["leetcode_solved"] = by_diff["All"]
                stats["leetcode_easy"] = by_diff.get("Easy", 0)
                stats["leetcode_medium"] = by_diff.get("Medium", 0)
                stats["leetcode_hard"] = by_diff.get("Hard", 0)
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass
    return stats


def _meander_pattern_def(pattern_id: str = "meander", tile: int = 24) -> str:
    """Authentic Greek key / meander motif drawn as a crisp repeating SVG pattern."""
    # Single 24x14 unit stroke forming an interlocking Greek key
    return f"""<pattern id="{pattern_id}" width="{tile}" height="14" patternUnits="userSpaceOnUse">
      <path d="M 0 12 H 16 V 2 H 6 V 8 H 12 V 6 H 10" fill="none" stroke="{PALETTE['clay']}" stroke-width="1.35" stroke-opacity="0.55" stroke-linecap="square" stroke-linejoin="miter"/>
      <path d="M 16 12 H 24" fill="none" stroke="{PALETTE['clay']}" stroke-width="1.35" stroke-opacity="0.55" stroke-linecap="square"/>
    </pattern>"""


def _olive_sprig(cx: float, cy: float, angle: float, flip: int = 1) -> str:
    """Minimal Attic red-figure olive sprig curving gently around the vignette."""
    leaves = []
    for i in range(5):
        t = i / 4.0
        lx = -26 + t * 52
        ly = -math.sin(t * math.pi) * 5 * flip
        rot = (-32 + t * 30) * flip
        leaves.append(
            f'<ellipse cx="{lx:.1f}" cy="{ly - 5 * flip:.1f}" rx="5.5" ry="2.0" '
            f'transform="rotate({rot:.1f} {lx:.1f} {ly - 5 * flip:.1f})" fill="{PALETTE["clay"]}" fill-opacity="0.62"/>'
        )
    return (
        f'<g transform="translate({cx:.1f} {cy:.1f}) rotate({angle:.1f})">'
        f'<path d="M -30 0 Q 0 {-9 * flip} 30 0" fill="none" stroke="{PALETTE["bronze"]}" stroke-width="1.15" stroke-opacity="0.65"/>'
        f'{"".join(leaves)}'
        f"</g>"
    )


def build_header_svg(profile: dict[str, Any]) -> str:
    """Create assets/header.svg (900x246): Attic red-figure pottery header."""
    name = html.escape(profile["display_name"])
    eyebrow = html.escape(profile["eyebrow"].upper())
    tagline = html.escape(profile["tagline"])
    username = html.escape(profile["username"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="246" viewBox="0 0 900 246" fill="none" role="img" aria-label="{name} — Greek pottery style header with Spartan shields and crested helmet">
  <defs>
    {_meander_pattern_def("meanderTop", 24)}
    <clipPath id="cardClip">
      <rect x="1" y="1" width="898" height="244" rx="10"/>
    </clipPath>
  </defs>

  <!-- Vessel surface -->
  <rect x="1" y="1" width="898" height="244" rx="10" fill="{PALETTE['slip']}" stroke="{PALETTE['rim']}" stroke-width="1.5"/>

  <g clip-path="url(#cardClip)">
    <!-- Subtle inner ceramic band -->
    <rect x="0" y="34" width="900" height="178" fill="{PALETTE['slip_warm']}" fill-opacity="0.55"/>

    <!-- Top & bottom Greek key meander borders -->
    <line x1="0" y1="14" x2="900" y2="14" stroke="{PALETTE['rim']}" stroke-width="0.9" stroke-opacity="0.7"/>
    <rect x="0" y="16" width="900" height="14" fill="url(#meanderTop)"/>
    <line x1="0" y1="33" x2="900" y2="33" stroke="{PALETTE['rim']}" stroke-width="0.9" stroke-opacity="0.7"/>

    <line x1="0" y1="213" x2="900" y2="213" stroke="{PALETTE['rim']}" stroke-width="0.9" stroke-opacity="0.7"/>
    <rect x="0" y="216" width="900" height="14" fill="url(#meanderTop)"/>
    <line x1="0" y1="232" x2="900" y2="232" stroke="{PALETTE['rim']}" stroke-width="0.9" stroke-opacity="0.7"/>

    <!-- Left: editorial serif typography -->
    <g transform="translate(52, 92)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" letter-spacing="2.4" fill="{PALETTE['clay_bright']}">{eyebrow}</text>
      <text x="0" y="50" font-family="Georgia, 'Iowan Old Style', 'Palatino Linotype', 'Times New Roman', serif" font-size="46" font-weight="700" letter-spacing="0.5" fill="{PALETTE['cream']}">{name}</text>
      <text x="0" y="80" font-family="Georgia, 'Iowan Old Style', 'Times New Roman', serif" font-style="italic" font-size="16" fill="{PALETTE['ochre']}">{tagline}</text>
      <line x1="0" y1="98" x2="54" y2="98" stroke="{PALETTE['clay']}" stroke-width="1.4"/>
      <text x="66" y="102" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.5" fill="{PALETTE['ochre']}" fill-opacity="0.85">@{username}</text>
    </g>

    <!-- Right: Attic red-figure Spartan frieze (two quiet flanking shields + center crested helm & Lambda aspis) -->
    <g transform="translate(698, 124)">
      <!-- Subtle terracotta sun/amphora halo ring -->
      <circle cx="0" cy="0" r="76" fill="none" stroke="{PALETTE['rim']}" stroke-width="0.9" stroke-opacity="0.5" stroke-dasharray="2 5"/>
      <circle cx="0" cy="0" r="64" fill="{PALETTE['clay']}" fill-opacity="0.06"/>

      <!-- Symmetrical upright dory spears tucked inside the meander borders -->
      <line x1="-66" y1="-64" x2="-66" y2="74" stroke="{PALETTE['bronze']}" stroke-width="2.0" stroke-opacity="0.82"/>
      <path d="M -66 -79 L -71.5 -61 L -66 -57 L -60.5 -61 Z" fill="{PALETTE['clay_bright']}"/>
      <polygon points="-66,79 -68.2,72 -63.8,72" fill="{PALETTE['rim']}"/>

      <line x1="66" y1="-64" x2="66" y2="74" stroke="{PALETTE['bronze']}" stroke-width="2.0" stroke-opacity="0.82"/>
      <path d="M 66 -79 L 60.5 -61 L 66 -57 L 71.5 -61 Z" fill="{PALETTE['clay_bright']}"/>
      <polygon points="66,79 63.8,72 68.2,72" fill="{PALETTE['rim']}"/>

      <!-- Left & right flanking shields (reserved slots 1 & 3) -->
      <g transform="translate(-100, 12) scale(0.7)" opacity="0.72">
        <circle cx="0" cy="0" r="38" fill="{PALETTE['slip']}" stroke="{PALETTE['bronze']}" stroke-width="3.2"/>
        <circle cx="0" cy="0" r="30" fill="none" stroke="{PALETTE['clay']}" stroke-width="1.2" stroke-opacity="0.62"/>
        <circle cx="0" cy="0" r="10" fill="none" stroke="{PALETTE['ochre']}" stroke-width="1.2" stroke-opacity="0.5" stroke-dasharray="3 3"/>
      </g>

      <g transform="translate(100, 12) scale(0.7)" opacity="0.72">
        <circle cx="0" cy="0" r="38" fill="{PALETTE['slip']}" stroke="{PALETTE['bronze']}" stroke-width="3.2"/>
        <circle cx="0" cy="0" r="30" fill="none" stroke="{PALETTE['clay']}" stroke-width="1.2" stroke-opacity="0.62"/>
        <circle cx="0" cy="0" r="10" fill="none" stroke="{PALETTE['ochre']}" stroke-width="1.2" stroke-opacity="0.5" stroke-dasharray="3 3"/>
      </g>

      <!-- Gentle olive sprigs tucked cleanly above the flanking shields -->
      {_olive_sprig(-100, -34, -22, 1)}
      {_olive_sprig(100, -34, 22, 1)}

      <!-- Classical front-facing Corinthian crest rising cleanly behind the center shield -->
      <g transform="translate(0, -40)">
        <!-- Tall upright arched horsehair plume -->
        <path d="M -28 -22 C -26 -40 26 -40 28 -22 C 20 -18 14 -16 8 -14 L -8 -14 C -14 -16 -20 -18 -28 -22 Z" fill="{PALETTE['clay']}" stroke="{PALETTE['cream']}" stroke-width="0.85" stroke-opacity="0.4"/>
        <!-- Fine comb lines on crest -->
        <path d="M -18 -33 L -15 -18 M -9 -36 L -7 -16 M 0 -37 L 0 -15 M 9 -36 L 7 -16 M 18 -33 L 15 -18" fill="none" stroke="{PALETTE['slip']}" stroke-width="1.0" stroke-opacity="0.48"/>
        <!-- Crest holder stalk -->
        <rect x="-4" y="-16" width="8" height="7" rx="1.5" fill="{PALETTE['bronze']}"/>
        <!-- Helmet crown (matte Attic red-clay) -->
        <path d="M -19 16 C -21 -6 -13 -13 0 -13 C 13 -13 21 -6 19 16 L 13 26 L 3 20 L 0 26 L -3 20 L -13 26 Z" fill="{PALETTE['clay_bright']}" fill-opacity="0.92" stroke="{PALETTE['slip']}" stroke-width="1.3"/>
        <!-- Dark eye slits & narrow nasal guard -->
        <path d="M -13 3 L -4 6 L -5 10 L -14 8 Z" fill="{PALETTE['slip']}"/>
        <path d="M 13 3 L 4 6 L 5 10 L 14 8 Z" fill="{PALETTE['slip']}"/>
        <rect x="-1.6" y="3" width="3.2" height="12" fill="{PALETTE['slip_warm']}"/>
      </g>

      <!-- Center Spartan aspis shield with Lambda (Λ) -->
      <g transform="translate(0, 22)">
        <circle cx="0" cy="0" r="45" fill="{PALETTE['slip']}" stroke="{PALETTE['bronze']}" stroke-width="4.4"/>
        <circle cx="0" cy="0" r="38" fill="{PALETTE['clay']}" fill-opacity="0.92"/>
        <circle cx="0" cy="0" r="33" fill="none" stroke="{PALETTE['slip']}" stroke-width="1.4" stroke-opacity="0.72"/>
        <!-- Rivet dots around the bronze rim -->
        {"".join(
            f'<circle cx="{41.5 * math.cos(a):.1f}" cy="{41.5 * math.sin(a):.1f}" r="1.2" fill="{PALETTE["cream"]}" fill-opacity="0.7"/>'
            for a in [i * math.pi / 6 for i in range(12)]
        )}
        <!-- Crisp Attic Lambda -->
        <path d="M -17 18 L 0 -21 L 17 18" fill="none" stroke="{PALETTE['slip']}" stroke-width="7.0" stroke-linecap="butt" stroke-linejoin="miter"/>
        <path d="M -21 18 H -10 M 10 18 H 21" fill="none" stroke="{PALETTE['slip']}" stroke-width="3.0" stroke-linecap="square"/>
      </g>
    </g>
  </g>
</svg>
"""


def _month_labels(n_weeks: int, end_date_str: str) -> list[tuple[int, str]]:
    """Compute month tick positions (week_index, 'Jan') across the series without crowding."""
    try:
        end_date = dt.date.fromisoformat(end_date_str[:10])
    except ValueError:
        end_date = dt.date.today()
    labels: list[tuple[int, str]] = []
    last_month = None
    last_idx = -99
    for i in range(n_weeks):
        wk_date = end_date - dt.timedelta(weeks=(n_weeks - 1 - i))
        if wk_date.month != last_month:
            # Avoid overlapping adjacent labels (e.g. Dec + Jan on weeks 0 & 1)
            if i < n_weeks - 2 and (i - last_idx) >= 3:
                labels.append((i, wk_date.strftime("%b")))
                last_idx = i
            last_month = wk_date.month
    return labels


def build_spears_svg(profile: dict[str, Any], stats: dict[str, Any]) -> str:
    """Create assets/spears.svg (900x208): 52+ weeks of GitHub contributions as upright Spartan spears."""
    series: list[int] = [max(0, int(v)) for v in (stats.get("weekly_series") or [0] * 52)]
    if len(series) < 2:
        series = [0] * 52
    n = len(series)
    max_v = max(max(series), 1)
    contrib = int(stats.get("contributions_year", sum(series)))
    repos = int(stats.get("public_repos", 0))
    lc_solved = int(stats.get("leetcode_solved", 0))

    left_pad = 44
    right_pad = 44
    usable_w = 900 - left_pad - right_pad
    step = usable_w / max(n - 1, 1)
    base_y = 158
    max_h = 98

    spears: list[str] = []
    for i, val in enumerate(series):
        x = left_pad + i * step
        if val <= 0:
            # Quiet week: low bronze butt-spike socket resting on the ground line
            spears.append(
                f'<line x1="{x:.1f}" y1="{base_y - 5}" x2="{x:.1f}" y2="{base_y}" '
                f'stroke="{PALETTE["umber"]}" stroke-width="2" stroke-linecap="round"/>'
            )
            continue

        # Square-root scaling keeps single-commit weeks visible alongside burst weeks
        ratio = math.sqrt(val / max_v)
        shaft_h = 18 + ratio * (max_h - 18)
        tip_y = base_y - shaft_h
        is_peak = val >= max_v * 0.5
        head_color = PALETTE["clay_bright"] if is_peak else PALETTE["clay"] if val >= 3 else PALETTE["ochre"]
        shaft_color = PALETTE["bronze"] if is_peak else PALETTE["ochre"]
        shaft_opacity = 0.92 if is_peak else 0.72
        head_w = 3.8 if is_peak else 3.1
        head_h = 11.5 if is_peak else 9.0

        spears.append(
            f'<g>'
            f'<title>Week {i + 1}: {val} contribution{"s" if val != 1 else ""}</title>'
            # Ground butt-spike (sauroter)
            f'<polygon points="{x:.1f},{base_y + 2} {x - 1.6:.1f},{base_y - 2} {x + 1.6:.1f},{base_y - 2}" fill="{PALETTE["rim"]}"/>'
            # Shaft
            f'<line x1="{x:.1f}" y1="{base_y - 2}" x2="{x:.1f}" y2="{tip_y + head_h - 1:.1f}" '
            f'stroke="{shaft_color}" stroke-width="1.9" stroke-opacity="{shaft_opacity}"/>'
            # Subtle leather grip ring
            f'<line x1="{x - 1.8:.1f}" y1="{base_y - 11}" x2="{x + 1.8:.1f}" y2="{base_y - 11}" '
            f'stroke="{PALETTE["cream"]}" stroke-width="0.9" stroke-opacity="0.35"/>'
            # Leaf-shaped spearhead
            f'<path d="M {x:.1f} {tip_y:.1f} '
            f'L {x - head_w:.1f} {tip_y + head_h * 0.62:.1f} '
            f'L {x:.1f} {tip_y + head_h:.1f} '
            f'L {x + head_w:.1f} {tip_y + head_h * 0.62:.1f} Z" '
            f'fill="{head_color}"/>'
            f"</g>"
        )

    month_els = []
    for idx, label in _month_labels(n, str(stats.get("updated_at", ""))):
        mx = left_pad + idx * step
        month_els.append(
            f'<line x1="{mx:.1f}" y1="{base_y + 2}" x2="{mx:.1f}" y2="{base_y + 6}" stroke="{PALETTE["rim"]}" stroke-width="0.9"/>'
            f'<text x="{mx:.1f}" y="{base_y + 18}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="{PALETTE["ochre"]}" fill-opacity="0.78">{html.escape(label)}</text>'
        )

    right_parts = [f"{contrib:,} contributions", f"{repos} public repos"]
    if lc_solved > 0:
        right_parts.append(f"{lc_solved} LeetCode solved")
    summary = " · ".join(right_parts)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="208" viewBox="0 0 900 208" fill="none" role="img" aria-label="GitHub contributions over the past year drawn as one Spartan spear per week: {summary}">
  <rect x="1" y="1" width="898" height="206" rx="10" fill="{PALETTE['slip']}" stroke="{PALETTE['rim']}" stroke-width="1.5"/>

  <!-- Top header row -->
  <text x="44" y="34" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" letter-spacing="1.6" fill="{PALETTE['clay_bright']}">PAST YEAR · ONE SPEAR PER WEEK</text>
  <text x="856" y="34" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" fill="{PALETTE['cream']}" fill-opacity="0.9">{html.escape(summary)}</text>
  <line x1="44" y1="46" x2="856" y2="46" stroke="{PALETTE['umber']}" stroke-width="1"/>

  <!-- Subtle horizontal guide for scale -->
  <line x1="44" y1="{base_y - max_h * 0.5:.1f}" x2="856" y2="{base_y - max_h * 0.5:.1f}" stroke="{PALETTE['umber']}" stroke-width="0.75" stroke-dasharray="2 6" stroke-opacity="0.7"/>

  <!-- Spears -->
  <g>
    {"".join(spears)}
  </g>

  <!-- Ground baseline -->
  <line x1="36" y1="{base_y + 1.5}" x2="864" y2="{base_y + 1.5}" stroke="{PALETTE['rim']}" stroke-width="1.3"/>

  <!-- Month ticks -->
  <g>
    {"".join(month_els)}
  </g>

  <!-- Quiet bottom legend -->
  <g transform="translate(734, 193)" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9" fill="{PALETTE['ochre']}" fill-opacity="0.78">
    <line x1="0" y1="-6" x2="0" y2="0" stroke="{PALETTE['umber']}" stroke-width="2" stroke-linecap="round"/>
    <text x="6" y="0">0</text>
    <path d="M 32 -8 L 29.4 -2.5 L 32 0 L 34.6 -2.5 Z" fill="{PALETTE['ochre']}"/>
    <text x="39" y="0">low</text>
    <path d="M 74 -9.5 L 70.6 -3 L 74 0 L 77.4 -3 Z" fill="{PALETTE['clay_bright']}"/>
    <text x="82" y="0">peak</text>
  </g>
</svg>
"""


def main() -> None:
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    stats = load_cached_stats()
    stats = fetch_github_stats(profile["username"], stats)
    stats = fetch_leetcode_stats(profile.get("leetcode_username", ""), stats)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    STATS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)

    (ASSETS_DIR / "header.svg").write_text(build_header_svg(profile), encoding="utf-8")
    (ASSETS_DIR / "spears.svg").write_text(build_spears_svg(profile, stats), encoding="utf-8")
    STATS_CACHE_PATH.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    print(
        f"Generated header.svg & spears.svg "
        f"(github={stats['github_source']}, repos={stats['public_repos']}, "
        f"contributions={stats['contributions_year']}, leetcode={stats['leetcode_solved']})"
    )


if __name__ == "__main__":
    main()
