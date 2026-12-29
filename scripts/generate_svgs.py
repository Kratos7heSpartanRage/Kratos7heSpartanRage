"""Generate Dracula Terminal × Spartan Forge animated SVGs from live GitHub data.

Zero third-party dependencies (Python 3.11+ stdlib only).
Uses GITHUB_TOKEN (if provided by GitHub Actions) for full GraphQL contribution
history, and falls back gracefully to GitHub's public REST API when run locally.
"""

from __future__ import annotations

import html
import json
import math
import os
import random
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "profile.json"
ASSETS_DIR = ROOT / "assets"

# Dracula × Spartan Forge palette
PALETTE = {
    "bg_deep": "#14151c",
    "bg": "#1e1f29",
    "panel": "#282a36",
    "border": "#44475a",
    "fg": "#f8f8f2",
    "comment": "#6272a4",
    "purple": "#bd93f9",
    "pink": "#ff79c6",
    "cyan": "#8be9fd",
    "green": "#50fa7b",
    "amber": "#ffb86c",
    "crimson": "#ff5555",
    "ember": "#ff6e40",
}

LANG_COLORS = {
    "Python": "#8be9fd",
    "TypeScript": "#bd93f9",
    "JavaScript": "#ffb86c",
    "Jupyter Notebook": "#ff6e40",
    "HTML": "#ff5555",
    "CSS": "#ff79c6",
    "Shell": "#50fa7b",
    "Go": "#8be9fd",
    "C++": "#ff79c6",
    "C": "#6272a4",
}


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    token: str | None = None,
) -> dict[str, Any] | list[Any]:
    headers = {
        "User-Agent": "Kratos7heSpartanRage-Profile-Generator/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_stats(username: str) -> dict[str, Any]:
    """Fetch live GitHub stats via GraphQL (with token) or public REST fallback."""
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    stats: dict[str, Any] = {
        "public_repos": 18,
        "followers": 9,
        "stars": 1,
        "contributions_year": 0,
        "active_streak": 0,
        "weekly_series": [],
        "languages": [("Python", 71), ("JavaScript", 15), ("Jupyter Notebook", 14)],
        "source": "fallback",
    }

    # Public REST user + repos
    try:
        user = _http_json(f"https://api.github.com/users/{username}", token=token)
        if isinstance(user, dict):
            stats["public_repos"] = int(user.get("public_repos", stats["public_repos"]))
            stats["followers"] = int(user.get("followers", stats["followers"]))
            stats["source"] = "github_rest"

        repos = _http_json(
            f"https://api.github.com/users/{username}/repos?per_page=100&type=owner",
            token=token,
        )
        if isinstance(repos, list):
            own = [r for r in repos if not r.get("fork")]
            stats["stars"] = sum(int(r.get("stargazers_count", 0)) for r in own)
            counts: dict[str, int] = {}
            for r in own:
                lang = r.get("language")
                if lang:
                    counts[lang] = counts.get(lang, 0) + 1
            total = sum(counts.values())
            if total > 0:
                top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:4]
                stats["languages"] = [(k, max(1, round(v / total * 100))) for k, v in top]
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    # GraphQL for real 52-week contribution pulse (available inside GitHub Actions)
    if token:
        query = """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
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
                token=token,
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
                        sum(d.get("contributionCount", 0) for d in w.get("contributionDays", []))
                        for w in weeks
                    ]
                    stats["weekly_series"] = weekly
                    stats["contributions_year"] = int(cal.get("totalContributions", sum(weekly)))
                    # Compute current streak from flattened days
                    days = [
                        d.get("contributionCount", 0)
                        for w in weeks
                        for d in w.get("contributionDays", [])
                    ]
                    streak = 0
                    for count in reversed(days):
                        if count > 0:
                            streak += 1
                        elif streak > 0:
                            break
                    stats["active_streak"] = streak
                    stats["source"] = "github_graphql"
        except (urllib.error.URLError, TimeoutError, ValueError):
            pass

    # Deterministic forge-pulse curve when running locally without a GraphQL token
    if not stats["weekly_series"]:
        rng = random.Random(f"{username}-{stats['public_repos']}")
        series = []
        base = max(2, stats["public_repos"] // 4)
        for i in range(40):
            wave = math.sin(i / 4.2) * 0.45 + 0.55
            spike = 1.6 if i in (8, 17, 26, 33, 37) else 1.0
            val = max(1, int(round((base * wave * spike) + rng.uniform(0, 4))))
            series.append(val)
        stats["weekly_series"] = series

    return stats


def _ember_particles(count: int, seed: int, width: int, height: int) -> str:
    rng = random.Random(seed)
    els = []
    colors = [PALETTE["crimson"], PALETTE["ember"], PALETTE["amber"], PALETTE["purple"]]
    for idx in range(count):
        cx = rng.uniform(28, width - 28)
        start_y = rng.uniform(height - 32, height - 4)
        r = rng.uniform(1.1, 2.7)
        dur = rng.uniform(4.2, 8.5)
        delay = -rng.uniform(0.0, dur)
        drift = rng.uniform(-18, 18)
        color = colors[idx % len(colors)]
        els.append(
            f'<circle cx="{cx:.1f}" cy="{start_y:.1f}" r="{r:.1f}" fill="{color}" opacity="0">'
            f'<animate attributeName="cy" values="{start_y:.1f};{start_y - rng.uniform(75, 165):.1f}" '
            f'dur="{dur:.1f}s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cx" values="{cx:.1f};{cx + drift:.1f}" '
            f'dur="{dur:.1f}s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.9;0.5;0" '
            f'keyTimes="0;0.2;0.7;1" dur="{dur:.1f}s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
            f"</circle>"
        )
    return "\n    ".join(els)


def build_hero_svg(profile: dict[str, Any], stats: dict[str, Any]) -> str:
    """Create assets/spartan-forge-banner.svg (900x240)."""
    name = html.escape(profile["display_name"].upper())
    motto = html.escape(profile["motto"])
    subtitle = html.escape(profile["subtitle"])
    host = html.escape(profile["terminal_host"])
    repos = stats["public_repos"]
    contrib = stats["contributions_year"]
    badge_text = (
        f"FORGE ACTIVE · {contrib:,} COMMITS / YR"
        if contrib > 0
        else f"FORGE ACTIVE · {repos} PUBLIC REPOS"
    )
    ember_count = 26 if contrib > 400 else 20
    embers = _ember_particles(ember_count, seed=42, width=900, height=240)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="240" viewBox="0 0 900 240" fill="none" role="img" aria-label="{name} — {motto}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="900" y2="240" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#14151c"/>
      <stop offset="55%" stop-color="#1e1f29"/>
      <stop offset="100%" stop-color="#282a36"/>
    </linearGradient>
    <linearGradient id="forgeLine" x1="0" y1="0" x2="900" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#bd93f9" stop-opacity="0"/>
      <stop offset="28%" stop-color="#bd93f9"/>
      <stop offset="60%" stop-color="#ff5555"/>
      <stop offset="82%" stop-color="#ffb86c"/>
      <stop offset="100%" stop-color="#ffb86c" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="forgeGlow" cx="72%" cy="96%" r="55%">
      <stop offset="0%" stop-color="#ff5555" stop-opacity="0.28"/>
      <stop offset="48%" stop-color="#bd93f9" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#14151c" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="crestGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffb86c"/>
      <stop offset="50%" stop-color="#ff5555"/>
      <stop offset="100%" stop-color="#bd93f9"/>
    </linearGradient>
    <filter id="softGlow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">
      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#44475a" stroke-opacity="0.22" stroke-width="0.7"/>
    </pattern>
  </defs>

  <!-- Outer card -->
  <rect x="1" y="1" width="898" height="238" rx="16" fill="url(#bg)" stroke="#44475a" stroke-width="1.5"/>
  <rect x="1" y="1" width="898" height="238" rx="16" fill="url(#grid)"/>
  <rect x="1" y="1" width="898" height="238" rx="16" fill="url(#forgeGlow)"/>

  <!-- Terminal top bar -->
  <path d="M 1 17 Q 1 1 17 1 H 883 Q 899 1 899 17 V 38 H 1 Z" fill="#191a21" fill-opacity="0.92"/>
  <line x1="1" y1="38" x2="899" y2="38" stroke="#44475a" stroke-width="1"/>
  <circle cx="26" cy="20" r="5.5" fill="#ff5555"/>
  <circle cx="46" cy="20" r="5.5" fill="#ffb86c"/>
  <circle cx="66" cy="20" r="5.5" fill="#50fa7b"/>
  <text x="90" y="24" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12" fill="#6272a4">{host}: ~/spartan-forge</text>

  <!-- Live status pill -->
  <rect x="646" y="9" width="232" height="21" rx="10.5" fill="#282a36" stroke="#ff5555" stroke-opacity="0.55"/>
  <circle cx="661" cy="19.5" r="3.5" fill="#ff6e40">
    <animate attributeName="opacity" values="1;0.35;1" dur="2.1s" repeatCount="indefinite"/>
  </circle>
  <text x="673" y="23.5" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" font-weight="600" fill="#f8f8f2" letter-spacing="0.4">{badge_text}</text>

  <!-- Animated rising embers -->
  <g>
    {embers}
  </g>

  <!-- Subtle Spartan Lambda / Shield geometric emblem -->
  <g transform="translate(718, 62)" opacity="0.92">
    <path d="M 65 4 L 122 24 V 74 C 122 110 96 134 65 148 C 34 134 8 110 8 74 V 24 Z" fill="#14151c" fill-opacity="0.65" stroke="url(#crestGrad)" stroke-width="2.2" filter="url(#softGlow)"/>
    <path d="M 65 18 L 110 34 V 72 C 110 100 90 120 65 133 C 40 120 20 100 20 72 V 34 Z" fill="none" stroke="#44475a" stroke-width="1" stroke-dasharray="4 4"/>
    <!-- Stylized Spartan Lambda (Λ) -->
    <path d="M 38 106 L 65 42 L 92 106" fill="none" stroke="url(#crestGrad)" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M 52 84 H 78" fill="none" stroke="#ffb86c" stroke-width="2.5" stroke-linecap="round" opacity="0.85"/>
    <circle cx="65" cy="42" r="3.5" fill="#ffb86c">
      <animate attributeName="r" values="3.5;5.2;3.5" dur="2.6s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0.9;0.5;0.9" dur="2.6s" repeatCount="indefinite"/>
    </circle>
  </g>

  <!-- Hero typography -->
  <g transform="translate(46, 86)">
    <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12.5" fill="#bd93f9" font-weight="600">$ whoami</text>
    <text x="0" y="42" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="40" font-weight="800" letter-spacing="1.4" fill="#f8f8f2">{name}</text>
    <text x="0" y="72" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="14" fill="#ffb86c">“{motto}”</text>
    <text x="0" y="100" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="13.5" fill="#8be9fd" letter-spacing="0.4">{subtitle}</text>
  </g>

  <!-- Glowing forge horizon line -->
  <line x1="20" y1="224" x2="880" y2="224" stroke="url(#forgeLine)" stroke-width="2.5" filter="url(#softGlow)"/>
</svg>
"""


def build_telemetry_svg(profile: dict[str, Any], stats: dict[str, Any]) -> str:
    """Create assets/dracula-telemetry.svg (900x280) with live stats, languages & pulse wave."""
    series: list[int] = stats["weekly_series"]
    n = max(len(series), 2)
    max_v = max(max(series), 1)

    # Sparkline area dimensions (right panel)
    gx, gy, gw, gh = 452, 66, 408, 126
    pts = []
    for i, v in enumerate(series):
        px = gx + (i / (n - 1)) * gw
        py = gy + gh - (v / max_v) * (gh - 14) - 4
        pts.append((px, py))

    line_d = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))
    area_d = f"{line_d} L {gx + gw:.1f} {gy + gh:.1f} L {gx:.1f} {gy + gh:.1f} Z"

    # Subtle glowing nodes on peaks
    peak_nodes = []
    for i, (x, y) in enumerate(pts):
        if i in (0, len(pts) - 1) or (
            0 < i < len(pts) - 1 and series[i] >= series[i - 1] and series[i] >= series[i + 1] and series[i] >= max_v * 0.72
        ):
            color = PALETTE["amber"] if series[i] >= max_v * 0.85 else PALETTE["crimson"]
            peak_nodes.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{color}" filter="url(#pGlow)">'
                f'<animate attributeName="r" values="3.0;4.6;3.0" dur="{2.2 + (i % 3) * 0.6:.1f}s" repeatCount="indefinite"/>'
                f"</circle>"
            )

    # Horizontal language bars (bottom right)
    lang_els = []
    bar_x = 452
    bar_y = 228
    bar_total_w = 408
    cursor = bar_x
    legend_x = bar_x
    total_pct = max(sum(p for _, p in stats["languages"]), 1)
    for lang, pct in stats["languages"]:
        w = max(8, (pct / total_pct) * bar_total_w)
        col = LANG_COLORS.get(lang, PALETTE["purple"])
        lang_els.append(
            f'<rect x="{cursor:.1f}" y="{bar_y}" width="{w - 2:.1f}" height="8" rx="4" fill="{col}"/>'
        )
        cursor += w
        label = html.escape(f"{lang} {pct}%")
        lang_els.append(
            f'<circle cx="{legend_x + 4:.1f}" cy="{bar_y + 24}" r="3.5" fill="{col}"/>'
            f'<text x="{legend_x + 12:.1f}" y="{bar_y + 28}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" fill="#f8f8f2">{label}</text>'
        )
        legend_x += max(82, len(label) * 7.2 + 22)

    handle = html.escape(profile["username"])
    location = html.escape(profile["location"])
    contrib_label = (
        f"{stats['contributions_year']:,} (last 12 mo)"
        if stats["contributions_year"] > 0
        else "synced via Actions"
    )
    streak_label = (
        f"{stats['active_streak']} day(s)" if stats["active_streak"] > 0 else "tracked daily"
    )
    pulse_note = (
        "LIVE CONTRIBUTION PULSE · GRAPHQL"
        if stats["source"] == "github_graphql"
        else "FORGE PULSE · RUN ACTION FOR GRAPHQL"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="284" viewBox="0 0 900 284" fill="none" role="img" aria-label="Dracula Terminal Telemetry for {handle}">
  <defs>
    <linearGradient id="tBg" x1="0" y1="0" x2="900" y2="284" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#191a21"/>
      <stop offset="100%" stop-color="#21222c"/>
    </linearGradient>
    <linearGradient id="pulseStroke" x1="{gx}" y1="0" x2="{gx + gw}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#bd93f9"/>
      <stop offset="52%" stop-color="#ff5555"/>
      <stop offset="100%" stop-color="#ffb86c"/>
    </linearGradient>
    <linearGradient id="pulseArea" x1="0" y1="{gy}" x2="0" y2="{gy + gh}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#ff5555" stop-opacity="0.34"/>
      <stop offset="65%" stop-color="#bd93f9" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#191a21" stop-opacity="0"/>
    </linearGradient>
    <filter id="pGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect x="1" y="1" width="898" height="282" rx="16" fill="url(#tBg)" stroke="#44475a" stroke-width="1.5"/>

  <!-- Left panel: Dracula neofetch -->
  <rect x="20" y="20" width="404" height="244" rx="12" fill="#282a36" stroke="#44475a" stroke-width="1"/>
  <text x="40" y="48" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="13" font-weight="700" fill="#50fa7b">$ neofetch --spartan</text>
  <line x1="40" y1="60" x2="404" y2="60" stroke="#44475a" stroke-width="1"/>

  <g font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12.2">
    <text x="40" y="88" fill="#bd93f9">handle</text>      <text x="150" y="88" fill="#f8f8f2">@{handle}</text>
    <text x="40" y="114" fill="#bd93f9">location</text>   <text x="150" y="114" fill="#f8f8f2">{location}</text>
    <text x="40" y="140" fill="#bd93f9">public_repos</text><text x="150" y="140" fill="#8be9fd" font-weight="700">{stats['public_repos']}</text>
    <text x="40" y="166" fill="#bd93f9">stars</text>      <text x="150" y="166" fill="#ffb86c" font-weight="700">{stats['stars']}</text>
    <text x="40" y="192" fill="#bd93f9">followers</text>  <text x="150" y="192" fill="#50fa7b" font-weight="700">{stats['followers']}</text>
    <text x="40" y="218" fill="#bd93f9">commits</text>    <text x="150" y="218" fill="#ff79c6">{contrib_label}</text>
    <text x="40" y="244" fill="#bd93f9">streak</text>     <text x="150" y="244" fill="#ff6e40">{streak_label}</text>
  </g>

  <!-- Right panel: Animated forge activity waveform -->
  <rect x="438" y="20" width="442" height="244" rx="12" fill="#282a36" stroke="#44475a" stroke-width="1"/>
  <text x="454" y="46" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.2" font-weight="700" fill="#ffb86c" letter-spacing="0.4">{pulse_note}</text>

  <!-- Subtle horizontal gridlines -->
  <line x1="{gx}" y1="{gy}" x2="{gx + gw}" y2="{gy}" stroke="#44475a" stroke-opacity="0.45" stroke-dasharray="3 4"/>
  <line x1="{gx}" y1="{gy + gh * 0.5:.1f}" x2="{gx + gw}" y2="{gy + gh * 0.5:.1f}" stroke="#44475a" stroke-opacity="0.45" stroke-dasharray="3 4"/>
  <line x1="{gx}" y1="{gy + gh}" x2="{gx + gw}" y2="{gy + gh}" stroke="#44475a" stroke-opacity="0.7"/>

  <!-- Pulse fill + glowing stroke -->
  <path d="{area_d}" fill="url(#pulseArea)"/>
  <path d="{line_d}" fill="none" stroke="url(#pulseStroke)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" filter="url(#pGlow)"/>

  <!-- Animated peak embers -->
  {"".join(peak_nodes)}

  <!-- Top languages breakdown -->
  <text x="454" y="218" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" fill="#6272a4">TOP LANGUAGES (OWN PUBLIC REPOS)</text>
  {"".join(lang_els)}
</svg>
"""


def main() -> None:
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    stats = fetch_github_stats(profile["username"])
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    hero_svg = build_hero_svg(profile, stats)
    tel_svg = build_telemetry_svg(profile, stats)

    (ASSETS_DIR / "spartan-forge-banner.svg").write_text(hero_svg, encoding="utf-8")
    (ASSETS_DIR / "dracula-telemetry.svg").write_text(tel_svg, encoding="utf-8")
    print(
        f"Generated SVGs using source={stats['source']} "
        f"(repos={stats['public_repos']}, followers={stats['followers']}, stars={stats['stars']}, "
        f"contributions={stats['contributions_year']})"
    )


if __name__ == "__main__":
    main()
