#!/usr/bin/env python3
"""Render GitHub Profile README and all terminal dashboard assets from verified profile data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from generate_charts import generate_all_assets

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_PATH = ROOT_DIR / "data" / "profile-stats.json"
DEFAULT_ASSETS_DIR = ROOT_DIR / "assets"
DEFAULT_README_PATH = ROOT_DIR / "README.md"


def status_badge_markdown(state: str) -> str:
    if state == "active":
        return '<img src="./assets/dot-active.svg" alt="Active" height="20" valign="middle" />'
    if state == "recent":
        return '<img src="./assets/dot-recent.svg" alt="Recent" height="20" valign="middle" />'
    return '<img src="./assets/dot-quiet.svg" alt="Quiet" height="20" valign="middle" />'


def build_readme_markdown(stats: dict[str, Any]) -> str:
    profile = stats["profile"]
    metrics = stats["metrics"]
    holdings = stats.get("holdings", [])

    holdings_rows: list[str] = []
    for item in holdings:
        sym = f"`{item['symbol']}`"
        repo_link = f"[**{item['name']}**]({item['url']})"
        tech = f"`{item['technology']}`"
        stars = f"**★ {item['stars']}**"
        activity_cell = f"{status_badge_markdown(item['activity_state'])} &nbsp; `{item['pushed_date']}`"
        holdings_rows.append(f"| {sym} | {repo_link} | {tech} | {stars} | {activity_cell} |")

    holdings_table = "\n".join(
        [
            "| Symbol | Repository | Technology | Stars | Activity (Last Push) |",
            "| :--- | :--- | :--- | :---: | :--- |",
            *holdings_rows,
        ]
    )

    repo_footer_links = " · ".join(f"[{h['name']}]({h['url']})" for h in holdings)
    social_links = [f"[GitHub Profile]({profile['url']})"]
    if profile.get("linkedin_url"):
        social_links.append(f"[LinkedIn]({profile['linkedin_url']})")

    latest_candle = stats["candles_26w"][-1] if stats.get("candles_26w") else {"close": 0.0, "volume": 0}
    streak_note = (
        f"Current streak: `{metrics['current_streak_days']} days` · "
        f"Best streak: `{metrics['best_streak_days']} days` "
        + (
            f"(`{metrics['best_streak_start']}` to `{metrics['best_streak_end']}`)"
            if metrics.get("best_streak_start")
            else ""
        )
    )

    readme = f"""<div align="center">

<a href="{profile['url']}">
  <img src="./assets/header.svg" alt="$AIYAN — Aiyan Iqbal GitHub Terminal Header" width="100%" />
</a>

<br />

<img src="./assets/project-ticker.gif" alt="Verified Repository Quote Tape" width="100%" />

</div>

---

<div align="center">

<img src="./assets/candlestick-chart.gif" alt="26-Week Contribution Activity Index & Volume Candlestick Chart" width="100%" />

</div>

<details>
<summary>Chart Calculation &amp; Activity Index Formula (Verified Data · As of {stats['as_of_date']})</summary>

- **Candles (`O_w`, `C_w`)**: Weekly Sunday–Saturday contribution sums (`V_w`) from GitHub's 26-week contribution calendar drive an exponential activity index: `C_w = 0.80 * O_w + V_w`, where `O_w = C_(w-1)` (seeded over prior trailing calendar weeks).
- **Bullish vs Bearish**: Green (`#32D05B`) when weekly contributions push `C_w > O_w`; Red (`#FA514E`) when natural decay outweighs new weekly commits (`C_w < O_w`).
- **Volume Pane**: Exact raw integer contributions `V_w` per week (`{metrics['contributions_26w']}` total across `26` weeks; latest closing index `{latest_candle['close']:.2f}`).

</details>

---

### ▲ HOLDINGS

{holdings_table}

> Status reflects **actual latest code push (`pushed_at`)** as of `{stats['as_of_date']}`: Active (`<= 21d`), Recent (`22–60d`), Quiet (`> 60d`).

---

### ▲ SECTOR ALLOCATION

<div align="center">
  <img src="./assets/language-allocation.svg" alt="Programming Language Allocation by GitHub Byte Count" width="100%" />
</div>

---

### ▲ VOLUME · 26 WEEKS

<div align="center">
  <img src="./assets/contribution-heatmap.svg" alt="26-Week GitHub Contribution Heatmap and Streaks" width="100%" />
</div>

> {streak_note} · Contributions this year (`{stats['as_of_date'][:4]}`): `{metrics['contributions_this_year']}`.

---

### ▲ DEVELOPER ACTIVITY

<div align="center">
  <img src="./assets/activity-panel.svg" alt="Recent Public Developer Activity and Repository Cadence" width="100%" />
</div>

---

### ▲ COMPANY PROFILE

<div align="center">
  <img src="./assets/company-profile.svg" alt="Aiyan Iqbal Developer Company Profile Card" width="100%" />
</div>

---

<div align="center">

`BUILT BY AIYAN IQBAL · KEEP BUILDING · KEEP SHIPPING`

{" · ".join(social_links)}

**Verified Repositories:** {repo_footer_links}

<sub>Self-updating terminal profile · Synced cleanly via GitHub Actions without third-party stat proxies.</sub>

</div>
"""
    return readme


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate README.md and all visual assets.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--assets-dir", type=Path, default=DEFAULT_ASSETS_DIR)
    parser.add_argument("--readme", type=Path, default=DEFAULT_README_PATH)
    args = parser.parse_args()

    stats = json.loads(args.data.read_text(encoding="utf-8"))
    generate_all_assets(args.data, args.assets_dir)
    readme_text = build_readme_markdown(stats)
    args.readme.write_text(readme_text, encoding="utf-8")
    print(f"Updated {args.readme} from {args.data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
