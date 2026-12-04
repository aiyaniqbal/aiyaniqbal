#!/usr/bin/env python3
"""Generate dark-terminal SVGs and animated GIFs from verified data/profile-stats.json."""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_PATH = ROOT_DIR / "data" / "profile-stats.json"
DEFAULT_ASSETS_DIR = ROOT_DIR / "assets"

# Exact design palette requested
BG = "#0B0F12"
CARD = "#101419"
SUBCARD = "#141A21"
BORDER = "#27313B"
GRID = "#1C242D"
GREEN = "#32D05B"
GREEN_DARK = "#174B27"
BLUE = "#3988D4"
YELLOW = "#F0DB4F"
PURPLE = "#AB87C4"
RED = "#FA514E"
RED_DARK = "#5E2326"
TEXT = "#E7EDF5"
MUTED = "#929BA7"
DIM = "#525D6B"

HEATMAP_COLORS = [
    ("#161C22", "#222B35"),  # level 0
    ("#134E2A", "#1C6B3B"),  # level 1
    ("#1D7A3F", "#289C53"),  # level 2
    ("#26A64D", "#32D05B"),  # level 3
    ("#32D05B", "#52E579"),  # level 4
]

LANG_BADGES: dict[str, tuple[str, str]] = {
    "TypeScript": ("TS", "#3988D4"),
    "JavaScript": ("JS", "#F0DB4F"),
    "Python": ("PY", "#32D05B"),
    "CSS": ("CS", "#AB87C4"),
    "HTML": ("HT", "#FA514E"),
    "C++": ("C+", "#3988D4"),
    "C": ("C", "#929BA7"),
    "Shell & Scripts": ("SH", "#929BA7"),
    "Batchfile": ("BT", "#929BA7"),
    "PowerShell": ("PS", "#3988D4"),
    "Shell": ("SH", "#32D05B"),
}


def find_font_file(candidates: list[str]) -> str | None:
    """Locate a reliable TTF font across Windows, macOS, and Ubuntu CI."""
    search_dirs: list[Path] = []
    spec = importlib.util.find_spec("matplotlib")
    if spec and spec.origin:
        search_dirs.append(Path(spec.origin).parent / "mpl-data" / "fonts" / "ttf")
    search_dirs.extend(
        [
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts/TTF"),
            Path("C:/Windows/Fonts"),
            Path("/System/Library/Fonts/Supplemental"),
        ]
    )
    for d in search_dirs:
        if not d.exists():
            continue
        for name in candidates:
            candidate = d / name
            if candidate.exists():
                return str(candidate)
    return None


def load_fonts(scale: int = 2) -> dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    mono_bold_path = find_font_file(["DejaVuSansMono-Bold.ttf", "consolab.ttf", "LiberationMono-Bold.ttf"])
    mono_reg_path = find_font_file(["DejaVuSansMono.ttf", "consola.ttf", "LiberationMono-Regular.ttf"])
    sans_bold_path = find_font_file(["DejaVuSans-Bold.ttf", "segoeuib.ttf", "LiberationSans-Bold.ttf"])
    sans_reg_path = find_font_file(["DejaVuSans.ttf", "segoeui.ttf", "LiberationSans-Regular.ttf"])

    def _font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        if path:
            return ImageFont.truetype(path, size * scale)
        return ImageFont.load_default()

    return {
        "mono_xl": _font(mono_bold_path, 16),
        "mono_lg": _font(mono_bold_path, 14),
        "mono_md": _font(mono_bold_path, 12),
        "mono_sm": _font(mono_reg_path, 11),
        "mono_xs": _font(mono_reg_path, 10),
        "sans_lg": _font(sans_bold_path, 14),
        "sans_sm": _font(sans_reg_path, 11),
    }


def fmt_bytes(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f} MB"
    if n >= 1_000:
        return f"{n / 1_000:.1f} KB"
    return f"{n} B"


def fmt_short_date(iso_date: str) -> str:
    try:
        dt = datetime.strptime(iso_date[:10], "%Y-%m-%d")
        return dt.strftime("%b %d").upper()
    except ValueError:
        return iso_date


def fmt_month_short(iso_date: str) -> str:
    try:
        dt = datetime.strptime(iso_date[:10], "%Y-%m-%d")
        return dt.strftime("%b").upper()
    except ValueError:
        return ""


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def blend_rgb(fg_hex: str, bg_hex: str, alpha: float) -> tuple[int, int, int]:
    fg = hex_to_rgb(fg_hex)
    bg = hex_to_rgb(bg_hex)
    return tuple(int(fg[i] * alpha + bg[i] * (1.0 - alpha)) for i in range(3))  # type: ignore[return-value]


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def generate_status_dots(assets_dir: Path) -> None:
    specs = [
        ("dot-active.svg", GREEN, "#112419", "#1E4D2D", "ACTIVE"),
        ("dot-recent.svg", YELLOW, "#242111", "#574D1E", "RECENT"),
        ("dot-quiet.svg", RED, "#261316", "#5D2528", "QUIET"),
    ]
    for filename, color, bg_fill, stroke, label in specs:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="84" height="22" viewBox="0 0 84 22" role="img" aria-label="{label}">'
            f'<rect x="0.5" y="0.5" width="83" height="21" rx="5" fill="{bg_fill}" stroke="{stroke}" stroke-width="1"/>'
            f'<circle cx="13" cy="11" r="3.5" fill="{color}"/>'
            f'<text x="23" y="14.5" fill="{color}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" '
            f'font-size="10.5" font-weight="700" letter-spacing="0.6">{label}</text>'
            f"</svg>\n"
        )
        (assets_dir / filename).write_text(svg, encoding="utf-8")


def generate_header_svg(stats: dict[str, Any], assets_dir: Path) -> None:
    profile = stats["profile"]
    metrics = stats["metrics"]
    as_of = stats.get("as_of_date", "")

    sector = profile.get("sector_badge", "SOFTWARE · DEV")
    sector_w = max(160, len(sector) * 6.8 + 24)

    delta_30d = metrics.get("delta_30d", 0)
    delta_pct = metrics.get("delta_30d_pct")
    last_30 = metrics.get("contributions_last_30d", 0)
    if delta_pct is not None:
        sign = "+" if delta_30d > 0 else ""
        delta_text = f"{last_30} ({sign}{delta_30d} / {sign}{delta_pct}%)"
    else:
        delta_text = f"{last_30} (30D)"
    delta_color = GREEN if delta_30d > 0 else (RED if delta_30d < 0 else MUTED)

    active_start = fmt_short_date(metrics.get("active_period_start", ""))
    active_end = fmt_short_date(metrics.get("active_period_end", ""))
    active_span = metrics.get("active_span_days", 0)

    avatar_uri = profile.get("avatar_data_uri", "")
    if avatar_uri:
        avatar_markup = f'<image href="{avatar_uri}" x="36" y="64" width="84" height="84" clip-path="url(#avatar-clip)" preserveAspectRatio="xMidYMid slice"/>'
    else:
        avatar_markup = (
            f'<circle cx="78" cy="106" r="42" fill="{SUBCARD}"/>'
            f'<text x="78" y="114" text-anchor="middle" fill="{GREEN}" font-family="monospace" font-size="24" font-weight="700">AI</text>'
        )

    kpis = [
        ("PUBLIC REPOS", str(profile["public_repos"]), TEXT),
        ("TOTAL STARS", f"★ {profile['total_stars']}", YELLOW),
        ("1Y CONTRIBS", str(metrics["contributions_last_year"]), GREEN),
        ("26W CONTRIBS", str(metrics["contributions_26w"]), BLUE),
        ("CODEBASE SIZE", fmt_bytes(metrics["total_language_bytes"]), PURPLE),
    ]
    kpi_svg = []
    slot_w = 864 / len(kpis)
    for idx, (k_label, k_val, k_col) in enumerate(kpis):
        kx = 8 + idx * slot_w
        if idx > 0:
            kpi_svg.append(f'<line x1="{kx:.1f}" y1="168" x2="{kx:.1f}" y2="204" stroke="{BORDER}" stroke-width="1"/>')
        cx = kx + slot_w / 2
        kpi_svg.append(
            f'<text x="{cx:.1f}" y="182" text-anchor="middle" fill="{MUTED}" '
            f'font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="9.5" letter-spacing="0.8">{k_label}</text>'
        )
        kpi_svg.append(
            f'<text x="{cx:.1f}" y="200" text-anchor="middle" fill="{k_col}" '
            f'font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="13.5" font-weight="700">{esc(k_val)}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="218" viewBox="0 0 880 218" role="img" aria-label="$AIYAN Developer Terminal Header">
  <defs>
    <clipPath id="avatar-clip">
      <circle cx="78" cy="106" r="42"/>
    </clipPath>
  </defs>
  <rect width="880" height="218" fill="{BG}"/>
  <rect x="8" y="8" width="864" height="202" rx="12" fill="{CARD}" stroke="{BORDER}" stroke-width="1.2"/>

  <!-- Top Terminal Chrome -->
  <line x1="8" y1="38" x2="872" y2="38" stroke="{BORDER}" stroke-width="1"/>
  <circle cx="28" cy="23" r="4.5" fill="{RED}"/>
  <circle cx="44" cy="23" r="4.5" fill="{YELLOW}"/>
  <circle cx="60" cy="23" r="4.5" fill="{GREEN}"/>
  <text x="78" y="26.5" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5" letter-spacing="0.8">TERMINAL // GITHUB.COM/{esc(profile['username'].upper())}</text>

  <circle cx="752" cy="23" r="4" fill="{GREEN}">
    <animate attributeName="opacity" values="1;0.25;1" dur="2.2s" repeatCount="indefinite"/>
  </circle>
  <text x="854" y="26.5" text-anchor="end" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10" font-weight="700" letter-spacing="0.6">SYNC {esc(as_of)}</text>

  <!-- Left Identity -->
  <circle cx="78" cy="106" r="45" fill="none" stroke="{GREEN}" stroke-width="1.6" stroke-opacity="0.75"/>
  <circle cx="78" cy="106" r="42" fill="{SUBCARD}"/>
  {avatar_markup}

  <text x="140" y="84" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="28" font-weight="700">$</text>
  <text x="160" y="84" fill="{TEXT}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="28" font-weight="700" letter-spacing="1.2">AIYAN</text>

  <rect x="278" y="63" width="{sector_w:.0f}" height="23" rx="5" fill="#112419" stroke="#1E4D2D" stroke-width="1"/>
  <text x="{278 + sector_w / 2:.1f}" y="78.5" text-anchor="middle" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5" font-weight="700" letter-spacing="0.5">{esc(sector)}</text>

  <text x="140" y="109" fill="{TEXT}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="17" font-weight="700">{esc(profile['name'])}</text>
  <text x="140" y="130" fill="{MUTED}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="12.5">{esc(profile['role'])}</text>
  <text x="140" y="149" fill="{BLUE}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="12">Building Software, AI &amp; ML Projects</text>

  <!-- Right Market Activity Panel -->
  <line x1="612" y1="48" x2="612" y2="156" stroke="{BORDER}" stroke-width="1"/>
  <text x="630" y="68" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5" letter-spacing="0.8">DEV ACTIVITY INDEX (26W)</text>
  <text x="630" y="96" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="25" font-weight="700">{metrics['momentum_index']:.2f}</text>
  <text x="854" y="94" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5">{metrics['contributions_26w']} CONTR / 26W</text>

  <text x="630" y="121" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10">30D DELTA:</text>
  <text x="854" y="121" text-anchor="end" fill="{delta_color}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5" font-weight="700">{esc(delta_text)}</text>

  <text x="630" y="141" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10">ACTIVE SPAN:</text>
  <text x="854" y="141" text-anchor="end" fill="{TEXT}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10" font-weight="700">{active_start}–{active_end} ({active_span}d)</text>

  <!-- Bottom KPI Strip -->
  <line x1="8" y1="165" x2="872" y2="165" stroke="{BORDER}" stroke-width="1"/>
  {''.join(kpi_svg)}
</svg>
"""
    (assets_dir / "header.svg").write_text(svg, encoding="utf-8")


def generate_heatmap_svg(stats: dict[str, Any], assets_dir: Path) -> None:
    weeks = stats["calendar_26w"]
    metrics = stats["metrics"]

    grid_x0 = 64
    grid_y0 = 72
    cell = 15
    gap = 4
    step = cell + gap

    cells_svg: list[str] = []
    month_labels: list[tuple[int, str]] = []
    last_month = ""

    for col_idx, week in enumerate(weeks):
        w_start = week["week_start"]
        m_label = fmt_month_short(w_start)
        if m_label and m_label != last_month and col_idx < len(weeks) - 1:
            month_labels.append((col_idx, m_label))
            last_month = m_label

        x = grid_x0 + col_idx * step
        for row_idx, day in enumerate(week["days"]):
            if not day.get("in_range", True):
                continue
            y = grid_y0 + row_idx * step
            lvl = max(0, min(4, int(day.get("level", 0))))
            fill_c, stroke_c = HEATMAP_COLORS[lvl]
            count = int(day.get("count", 0))
            delay = min(col_idx * 0.035, 1.1)
            anim = ""
            if count > 0:
                anim = f'<animate attributeName="opacity" from="0.2" to="1" dur="0.45s" begin="{delay:.2f}s" fill="freeze"/>'
            unit = "contribution" if count == 1 else "contributions"
            cells_svg.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{fill_c}" stroke="{stroke_c}" stroke-width="0.9">'
                f"<title>{esc(day['date'])}: {count} {unit}</title>{anim}</rect>"
            )

    month_svg = [
        f'<text x="{grid_x0 + c * step}" y="60" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10">{m}</text>'
        for c, m in month_labels
    ]

    day_names = [(1, "MON"), (3, "WED"), (5, "FRI")]
    day_svg = [
        f'<text x="26" y="{grid_y0 + r * step + 11}" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="9.5">{lbl}</text>'
        for r, lbl in day_names
    ]

    legend_boxes = []
    for idx, (fill_c, stroke_c) in enumerate(HEATMAP_COLORS):
        lx = 104 + idx * 17
        legend_boxes.append(f'<rect x="{lx}" y="228" width="12" height="12" rx="2.5" fill="{fill_c}" stroke="{stroke_c}" stroke-width="0.9"/>')

    cur_streak = metrics["current_streak_days"]
    best_streak = metrics["best_streak_days"]
    ytd = metrics["contributions_this_year"]
    best_range = (
        f"{fmt_short_date(metrics['best_streak_start'])} – {fmt_short_date(metrics['best_streak_end'])}"
        if metrics.get("best_streak_start")
        else "NO STREAK YET"
    )
    last_active = fmt_short_date(metrics.get("last_active_date") or "")

    stat_cards = [
        (
            "CURRENT CONSECUTIVE DAYS",
            f"{cur_streak} DAYS",
            f"LAST ACTIVE: {last_active}",
            GREEN if cur_streak > 0 else MUTED,
        ),
        (
            "BEST STREAK (1Y CALENDAR)",
            f"{best_streak} DAYS",
            best_range,
            YELLOW,
        ),
        (
            "CONTRIBUTIONS THIS YEAR",
            str(ytd),
            f"{metrics['active_days_26w']} ACTIVE DAYS IN 26W",
            BLUE,
        ),
    ]
    right_cards_svg = []
    for idx, (title, val, sub, col) in enumerate(stat_cards):
        ry = 56 + idx * 64
        right_cards_svg.append(
            f'<rect x="596" y="{ry}" width="256" height="54" rx="8" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="1"/>'
            f'<text x="610" y="{ry + 17}" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="9.5" letter-spacing="0.6">{title}</text>'
            f'<text x="610" y="{ry + 38}" fill="{col}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="18" font-weight="700">{esc(val)}</text>'
            f'<text x="840" y="{ry + 37}" text-anchor="end" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="9.5">{esc(sub)}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="270" viewBox="0 0 880 270" role="img" aria-label="Volume 26 Weeks Contribution Heatmap">
  <rect width="880" height="270" fill="{BG}"/>
  <rect x="8" y="8" width="864" height="254" rx="12" fill="{CARD}" stroke="{BORDER}" stroke-width="1.2"/>

  <text x="26" y="34" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="13" font-weight="700" letter-spacing="0.8">▲ VOLUME · 26 WEEKS</text>
  <text x="556" y="34" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10">{esc(metrics['contributions_26w'])} CONTRIBUTIONS IN 26W</text>
  <line x1="26" y1="44" x2="852" y2="44" stroke="{BORDER}" stroke-width="1"/>

  {''.join(month_svg)}
  {''.join(day_svg)}
  {''.join(cells_svg)}

  <text x="64" y="238" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">LESS</text>
  {''.join(legend_boxes)}
  <text x="195" y="238" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">MORE</text>
  <text x="556" y="238" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">DAILY CALENDAR · CONSECUTIVE DAYS STRICTLY MEASURED</text>

  <line x1="576" y1="54" x2="576" y2="246" stroke="{BORDER}" stroke-width="1"/>
  {''.join(right_cards_svg)}
</svg>
"""
    (assets_dir / "contribution-heatmap.svg").write_text(svg, encoding="utf-8")


def generate_language_allocation_svg(stats: dict[str, Any], assets_dir: Path) -> None:
    languages = stats["languages"]
    total_bytes = stats["metrics"]["total_language_bytes"]

    row_h = 40
    top_y = 64
    height = max(210, top_y + len(languages) * row_h + 36)

    rows_svg: list[str] = []
    bar_x = 228
    bar_max_w = 468
    for idx, lang in enumerate(languages):
        ry = top_y + idx * row_h
        name = lang["name"]
        pct = float(lang["percentage"])
        color = lang.get("color", BLUE)
        badge_code, badge_color = LANG_BADGES.get(name, (name[:2].upper(), color))
        fill_w = max(4.0, bar_max_w * min(pct, 100.0) / 100.0)
        delay = idx * 0.09

        rows_svg.append(
            f'<rect x="26" y="{ry}" width="26" height="26" rx="6" fill="{SUBCARD}" stroke="{badge_color}" stroke-width="1.1"/>'
            f'<text x="39" y="{ry + 17}" text-anchor="middle" fill="{badge_color}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10.5" font-weight="700">{esc(badge_code)}</text>'
            f'<text x="64" y="{ry + 17.5}" fill="{TEXT}" font-family="system-ui, -apple-system, \'Segoe UI\', sans-serif" font-size="13.5" font-weight="600">{esc(name)}</text>'
            f'<rect x="{bar_x}" y="{ry + 6}" width="{bar_max_w}" height="14" rx="7" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="0.9"/>'
            f'<rect x="{bar_x}" y="{ry + 6}" width="{fill_w:.1f}" height="14" rx="7" fill="{color}">'
            f'<animate attributeName="width" from="0" to="{fill_w:.1f}" dur="0.75s" begin="{delay:.2f}s" fill="freeze"/>'
            f"</rect>"
            f'<text x="772" y="{ry + 17.5}" text-anchor="end" fill="{TEXT}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="12.5" font-weight="700">{pct:.2f}%</text>'
            f'<text x="852" y="{ry + 17}" text-anchor="end" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10.5">{esc(fmt_bytes(lang["bytes"]))}</text>'
        )

    footer_y = height - 22
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="{height}" viewBox="0 0 880 {height}" role="img" aria-label="Sector Allocation Language Breakdown">
  <rect width="880" height="{height}" fill="{BG}"/>
  <rect x="8" y="8" width="864" height="{height - 16}" rx="12" fill="{CARD}" stroke="{BORDER}" stroke-width="1.2"/>

  <text x="26" y="34" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="13" font-weight="700" letter-spacing="0.8">▲ SECTOR ALLOCATION</text>
  <text x="852" y="34" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5">{esc(fmt_bytes(total_bytes))} ANALYZED · GITHUB REPO LANGUAGE API</text>
  <line x1="26" y1="45" x2="852" y2="45" stroke="{BORDER}" stroke-width="1"/>

  {''.join(rows_svg)}

  <text x="26" y="{footer_y}" fill="{DIM}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">ALLOCATION COMPUTED EXCLUSIVELY FROM NON-FORK PUBLIC REPOSITORY BYTE COUNTS</text>
</svg>
"""
    (assets_dir / "language-allocation.svg").write_text(svg, encoding="utf-8")


def generate_company_profile_svg(stats: dict[str, Any], assets_dir: Path) -> None:
    profile = stats["profile"]
    metrics = stats["metrics"]
    avatar_uri = profile.get("avatar_data_uri", "")
    if avatar_uri:
        avatar_markup = f'<image href="{avatar_uri}" x="32" y="68" width="76" height="76" clip-path="url(#cp-avatar)" preserveAspectRatio="xMidYMid slice"/>'
    else:
        avatar_markup = (
            f'<circle cx="70" cy="106" r="38" fill="{SUBCARD}"/>'
            f'<text x="70" y="114" text-anchor="middle" fill="{GREEN}" font-family="monospace" font-size="22" font-weight="700">AI</text>'
        )

    cards = [
        ("FOLLOWERS", str(profile["followers"]), "VERIFIED", TEXT),
        ("PUBLIC REPOS", str(profile["public_repos"]), f"{profile['project_repos_count']} PROJECTS + META", BLUE),
        ("TOTAL STARS", f"★ {profile['total_stars']}", "ACROSS ALL REPOS", YELLOW),
        ("LAST COMMIT", metrics.get("last_active_date") or "N/A", "LATEST CONTRIBUTION", GREEN),
    ]
    cards_svg = []
    for idx, (label, val, sub, col) in enumerate(cards):
        cx = 548 + (idx % 2) * 156
        cy = 62 + (idx // 2) * 72
        cards_svg.append(
            f'<rect x="{cx}" y="{cy}" width="146" height="62" rx="8" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="1"/>'
            f'<text x="{cx + 12}" y="{cy + 18}" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="9" letter-spacing="0.6">{label}</text>'
            f'<text x="{cx + 12}" y="{cy + 40}" fill="{col}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="16" font-weight="700">{esc(val)}</text>'
            f'<text x="{cx + 12}" y="{cy + 54}" fill="{DIM}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="8.5">{esc(sub)}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="218" viewBox="0 0 880 218" role="img" aria-label="Company Profile">
  <defs>
    <clipPath id="cp-avatar">
      <circle cx="70" cy="106" r="38"/>
    </clipPath>
  </defs>
  <rect width="880" height="218" fill="{BG}"/>
  <rect x="8" y="8" width="864" height="202" rx="12" fill="{CARD}" stroke="{BORDER}" stroke-width="1.2"/>

  <text x="26" y="34" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="13" font-weight="700" letter-spacing="0.8">▲ COMPANY PROFILE</text>
  <text x="852" y="34" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5">ISSUER: {esc(profile['name'].upper())} · MEMBER SINCE {esc(profile['created_at'])}</text>
  <line x1="26" y1="45" x2="852" y2="45" stroke="{BORDER}" stroke-width="1"/>

  <circle cx="70" cy="106" r="41" fill="none" stroke="{BORDER}" stroke-width="1.6"/>
  <circle cx="70" cy="106" r="38" fill="{SUBCARD}"/>
  {avatar_markup}

  <text x="126" y="84" fill="{TEXT}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="19" font-weight="700">{esc(profile['name'])}<tspan dx="10" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="12" font-weight="700">@{esc(profile['username'])}</tspan></text>
  <text x="126" y="106" fill="{MUTED}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="12.5">Computer Science Engineering Student</text>
  <text x="126" y="125" fill="{MUTED}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="12">Full-stack developer focused on TypeScript, Python, AI &amp; ML systems.</text>
  <text x="126" y="149" fill="{BLUE}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5">CORE FOCUS: FULL-STACK APPS · APPLIED ML · LLM SYSTEMS</text>

  <line x1="532" y1="58" x2="532" y2="196" stroke="{BORDER}" stroke-width="1"/>
  {''.join(cards_svg)}

  <text x="26" y="192" fill="{DIM}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">VERIFIED METRICS RETRIEVED FROM GITHUB REST API · NO SYNTHETIC VALUATIONS</text>
</svg>
"""
    (assets_dir / "company-profile.svg").write_text(svg, encoding="utf-8")


def generate_activity_panel_svg(stats: dict[str, Any], assets_dir: Path) -> None:
    events = stats.get("recent_activity", [])[:5]
    holdings = stats.get("holdings", [])[:5]
    languages = [l["name"] for l in stats.get("languages", [])[:5]]

    left_rows: list[str] = []
    if events:
        for idx, ev in enumerate(events):
            ey = 84 + idx * 32
            sha = ev.get("sha") or "branch"
            ev_type = ev.get("type", "EVENT")
            badge_col = GREEN if ev_type == "PUSH" else BLUE
            left_rows.append(
                f'<rect x="26" y="{ey}" width="406" height="25" rx="5" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="0.9"/>'
                f'<text x="36" y="{ey + 16}" fill="{badge_col}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10" font-weight="700">[{esc(ev_type[:4])}]</text>'
                f'<text x="82" y="{ey + 16}" fill="{TEXT}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="11" font-weight="600">{esc(ev["repo"][:25])}</text>'
                f'<text x="348" y="{ey + 16}" text-anchor="end" fill="{BLUE}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10">{esc(sha)}</text>'
                f'<text x="422" y="{ey + 16}" text-anchor="end" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10">{esc(ev["created_at"])}</text>'
            )
    else:
        left_rows.append(
            f'<text x="26" y="102" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="11">NO RECENT PUBLIC EVENTS RECORDED IN WINDOW</text>'
        )

    right_rows: list[str] = []
    max_days = max((max(h["days_since_push"], 1) for h in holdings), default=150)
    for idx, h in enumerate(holdings):
        ry = 84 + idx * 32
        state = h["activity_state"]
        col = GREEN if state == "active" else (YELLOW if state == "recent" else RED)
        freshness = max(0.12, 1.0 - min(h["days_since_push"], 180) / max(180.0, float(max_days)))
        bar_w = 122 * freshness
        repo_disp = h["name"][:24]
        right_rows.append(
            f'<text x="466" y="{ry + 16}" fill="{col}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10.5" font-weight="700">{esc(h["symbol"])}</text>'
            f'<text x="514" y="{ry + 16}" fill="{TEXT}" font-family="system-ui, -apple-system, \'Segoe UI\', sans-serif" font-size="11.5" font-weight="600">{esc(repo_disp)}</text>'
            f'<rect x="690" y="{ry + 7}" width="122" height="10" rx="5" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="0.8"/>'
            f'<rect x="690" y="{ry + 7}" width="{bar_w:.1f}" height="10" rx="5" fill="{col}"/>'
            f'<text x="852" y="{ry + 16}" text-anchor="end" fill="{MUTED}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10">{h["days_since_push"]}d</text>'
        )

    tech_pills = []
    px = 26
    for lang in languages:
        pw = max(62, len(lang) * 7.2 + 20)
        if px + pw > 852:
            break
        tech_pills.append(
            f'<rect x="{px}" y="250" width="{pw:.0f}" height="22" rx="5" fill="{SUBCARD}" stroke="{BORDER}" stroke-width="1"/>'
            f'<text x="{px + pw / 2:.1f}" y="264.5" text-anchor="middle" fill="{TEXT}" font-family="\'DejaVu Sans Mono\', Consolas, ui-monospace, monospace" font-size="10">{esc(lang)}</text>'
        )
        px += int(pw) + 8

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="290" viewBox="0 0 880 290" role="img" aria-label="Developer Activity Panel">
  <rect width="880" height="290" fill="{BG}"/>
  <rect x="8" y="8" width="864" height="274" rx="12" fill="{CARD}" stroke="{BORDER}" stroke-width="1.2"/>

  <text x="26" y="34" fill="{GREEN}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="13" font-weight="700" letter-spacing="0.8">▲ DEVELOPER ACTIVITY</text>
  <text x="852" y="34" text-anchor="end" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10.5">PUBLIC EVENT STREAM &amp; REPOSITORY CADENCE</text>
  <line x1="26" y1="45" x2="852" y2="45" stroke="{BORDER}" stroke-width="1"/>

  <text x="26" y="68" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10" letter-spacing="0.6">LATEST PUBLIC EVENTS</text>
  <text x="466" y="68" fill="{MUTED}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="10" letter-spacing="0.6">MOST RECENTLY PUSHED REPOSITORIES</text>
  <line x1="448" y1="56" x2="448" y2="238" stroke="{BORDER}" stroke-width="1"/>

  {''.join(left_rows)}
  {''.join(right_rows)}

  {''.join(tech_pills)}
  <text x="852" y="264.5" text-anchor="end" fill="{DIM}" font-family="'DejaVu Sans Mono', Consolas, ui-monospace, monospace" font-size="9.5">SOURCE: GITHUB EVENTS &amp; REPOS API</text>
</svg>
"""
    (assets_dir / "activity-panel.svg").write_text(svg, encoding="utf-8")


def generate_candlestick_gif(stats: dict[str, Any], assets_dir: Path) -> None:
    """Render an animated 26-week dark-terminal candlestick + volume GIF via 2x supersampled Pillow."""
    candles = stats["candles_26w"]
    if not candles:
        return

    w_out, h_out = 880, 412
    s = 2  # 2x supersampling for crisp anti-aliased text & candlesticks
    w, h = w_out * s, h_out * s
    fonts = load_fonts(scale=s)

    max_high = max((c["high"] for c in candles), default=10.0)
    y_max = max(5.0, math.ceil((max_high * 1.15) / 2.0) * 2.0)
    max_vol = max((c["volume"] for c in candles), default=1)
    max_vol = max(max_vol, 2)

    # Chart geometry in 1x coords, multiplied by s during draw
    c_left, c_right = 28, 824
    c_top, c_bottom = 66, 266
    v_top, v_bottom = 290, 356
    n = len(candles)
    col_w = (c_right - c_left) / n

    def map_y(val: float) -> float:
        return (c_bottom - (val / y_max) * (c_bottom - c_top)) * s

    def map_v_y(vol: int) -> float:
        return (v_bottom - (vol / max_vol) * (v_bottom - v_top)) * s

    # 4-week rolling baseline over closing index values
    ema4: list[float] = []
    alpha = 2.0 / 5.0
    prev_ema = candles[0]["close"]
    for c in candles:
        prev_ema = alpha * c["close"] + (1.0 - alpha) * prev_ema
        ema4.append(prev_ema)

    def render_frame(lit_count: int, cursor_idx: int | None = None) -> Image.Image:
        img = Image.new("RGB", (w, h), hex_to_rgb(BG))
        draw = ImageDraw.Draw(img)

        # Card & Border
        draw.rounded_rectangle([8 * s, 8 * s, (w_out - 8) * s, (h_out - 8) * s], radius=12 * s, fill=hex_to_rgb(CARD), outline=hex_to_rgb(BORDER), width=1 * s)

        # Title bar
        draw.text((26 * s, 21 * s), "▲ ACTIVITY INDEX · 26W CANDLESTICKS", font=fonts["mono_md"], fill=hex_to_rgb(GREEN))
        draw.text((26 * s, 39 * s), "FORMULA: CLOSE = 0.80 * OPEN + WEEKLY CONTRIBS  |  LOWER PANE: RAW WEEKLY VOLUME", font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))

        # Active readout pill in top right
        read_idx = min(max(0, lit_count - 1), n - 1)
        rc = candles[read_idx]
        rcol = GREEN if rc["direction"] == "up" else (RED if rc["direction"] == "down" else MUTED)
        draw.rounded_rectangle([622 * s, 18 * s, 854 * s, 48 * s], radius=6 * s, fill=hex_to_rgb(SUBCARD), outline=hex_to_rgb(BORDER), width=1 * s)
        draw.text((634 * s, 25 * s), f"WK {rc['week_start'][5:]}  C:{rc['close']:5.2f}  V:{rc['volume']}", font=fonts["mono_sm"], fill=hex_to_rgb(rcol))

        draw.line([(26 * s, 56 * s), (854 * s, 56 * s)], fill=hex_to_rgb(BORDER), width=1 * s)

        # Horizontal grid & Y axis labels (candles pane)
        ticks = 4
        for t in range(ticks + 1):
            val = y_max * t / ticks
            gy = map_y(val)
            draw.line([(c_left * s, gy), (c_right * s, gy)], fill=hex_to_rgb(GRID), width=1 * s)
            draw.text(((c_right + 8) * s, gy - 6 * s), f"{val:4.1f}", font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))

        # Subtle vertical grid every 4 weeks + X axis week labels
        for idx in range(0, n, 4):
            gx = (c_left + (idx + 0.5) * col_w) * s
            draw.line([(gx, c_top * s), (gx, v_bottom * s)], fill=hex_to_rgb(GRID), width=1 * s)
            draw.text((gx - 18 * s, (v_bottom + 7) * s), fmt_short_date(candles[idx]["week_start"]).title(), font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))

        # Volume divider
        draw.line([(c_left * s, (c_bottom + 10) * s), (c_right * s, (c_bottom + 10) * s)], fill=hex_to_rgb(BORDER), width=1 * s)
        draw.text((c_left * s, (c_bottom + 13) * s), "WEEKLY CONTRIBUTION VOLUME", font=fonts["mono_xs"], fill=hex_to_rgb(DIM))
        draw.text(((c_right + 8) * s, (v_top - 4) * s), f"{max_vol} max", font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))
        draw.text(((c_right + 8) * s, (v_bottom - 10) * s), "0", font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))

        # Ghost outline for unrevealed weeks (keeps chart useful even frozen at frame 0)
        ghost_candle_col = blend_rgb(BLUE, CARD, 0.16)
        ghost_vol_col = blend_rgb(DIM, CARD, 0.25)

        # Draw 4W EMA baseline up to lit_count (and ghost beyond)
        if lit_count >= 2:
            pts = [((c_left + (i + 0.5) * col_w) * s, map_y(ema4[i])) for i in range(lit_count)]
            draw.line(pts, fill=blend_rgb(BLUE, CARD, 0.72), width=int(1.6 * s))

        # Draw candles + volume bars
        body_half_w = max(5.0, col_w * 0.28)
        for idx, c in enumerate(candles):
            cx = (c_left + (idx + 0.5) * col_w) * s
            is_lit = idx < lit_count

            y_open = map_y(c["open"])
            y_close = map_y(c["close"])
            y_high = map_y(c["high"])
            y_low = map_y(c["low"])

            if is_lit:
                if c["direction"] == "up":
                    col = hex_to_rgb(GREEN)
                    vcol = blend_rgb(GREEN, CARD, 0.78)
                elif c["direction"] == "down":
                    col = hex_to_rgb(RED)
                    vcol = blend_rgb(RED, CARD, 0.78)
                else:
                    col = hex_to_rgb(DIM)
                    vcol = hex_to_rgb(GRID)
            else:
                col = ghost_candle_col
                vcol = ghost_vol_col

            # Wick
            draw.line([(cx, y_high), (cx, y_low)], fill=col, width=int(1.5 * s))

            # Body
            top_b = min(y_open, y_close)
            bot_b = max(y_open, y_close)
            if bot_b - top_b < 2.2 * s:
                mid = (top_b + bot_b) / 2.0
                top_b = mid - 1.1 * s
                bot_b = mid + 1.1 * s
            draw.rounded_rectangle(
                [cx - body_half_w * s, top_b, cx + body_half_w * s, bot_b],
                radius=1.5 * s,
                fill=col,
            )

            # Volume bar
            vy_base = v_bottom * s
            if c["volume"] > 0:
                vy_top = min(vy_base - 4 * s, map_v_y(c["volume"]))
                draw.rounded_rectangle(
                    [cx - body_half_w * s, vy_top, cx + body_half_w * s, vy_base],
                    radius=1.5 * s,
                    fill=vcol,
                )
                if is_lit and c["volume"] >= 3:
                    vtxt = str(c["volume"])
                    draw.text((cx - 3.5 * len(vtxt) * s, vy_top - 13 * s), vtxt, font=fonts["mono_xs"], fill=col)
            else:
                draw.rectangle([cx - body_half_w * s, vy_base - 1.5 * s, cx + body_half_w * s, vy_base], fill=hex_to_rgb(GRID))

        # Active terminal scanline during progressive sweep
        if cursor_idx is not None and 0 <= cursor_idx < n:
            scan_x = (c_left + (cursor_idx + 0.5) * col_w) * s
            draw.line([(scan_x, c_top * s), (scan_x, v_bottom * s)], fill=blend_rgb(BLUE, CARD, 0.45), width=1 * s)

        # Bottom Legend
        lx = 26
        legend_items = [
            ("box", GREEN, "INCREASED ACTIVITY"),
            ("box", RED, "ACTIVITY DECAY"),
            ("line", BLUE, "4W EMA BASELINE"),
            ("box", MUTED, "26W ROLLING WINDOW"),
        ]
        for kind, lcol, ltxt in legend_items:
            if kind == "line":
                draw.line([(lx * s, 385.5 * s), ((lx + 11) * s, 385.5 * s)], fill=hex_to_rgb(lcol), width=int(2.2 * s))
            else:
                draw.rounded_rectangle([lx * s, 381 * s, (lx + 9) * s, 390 * s], radius=2 * s, fill=hex_to_rgb(lcol))
            draw.text(((lx + 15) * s, 378 * s), ltxt, font=fonts["mono_xs"], fill=hex_to_rgb(MUTED))
            lx += int(len(ltxt) * 6.5) + 34

        return img.resize((w_out, h_out), Image.Resampling.LANCZOS)

    # Frames: start with 4 candles visible over ghost silhouette, sweep smoothly to all 26, hold final frame
    frames_rgb: list[Image.Image] = []
    durations: list[int] = []

    for count in range(4, n + 1):
        frames_rgb.append(render_frame(count, cursor_idx=count - 1))
        durations.append(110)

    # Final full settled frame held cleanly for 2.4s (without scanline)
    final_frame = render_frame(n, cursor_idx=None)
    frames_rgb.append(final_frame)
    durations.append(2400)

    # Build shared crisp 128-color palette from the completed frame so colors stay rock solid
    pal_img = final_frame.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    frames_p = [f.quantize(palette=pal_img, dither=Image.Dither.NONE) for f in frames_rgb]

    frames_p[0].save(
        assets_dir / "candlestick-chart.gif",
        save_all=True,
        append_images=frames_p[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


def generate_ticker_gif(stats: dict[str, Any], assets_dir: Path) -> None:
    """Render a seamless horizontal repository quote tape GIF via Pillow."""
    holdings = stats.get("holdings", [])
    w_out, h_out = 880, 44
    s = 2
    fonts = load_fonts(scale=s)

    if not holdings:
        items = [{"name": stats["profile"]["username"], "stars": 0, "activity_state": "active", "symbol": "USER"}]
    else:
        items = holdings

    # Compute exact width of one full ticker loop ribbon
    measure_img = Image.new("RGB", (10, 10))
    measure_draw = ImageDraw.Draw(measure_img)

    segments: list[tuple[str, str, int, str, str]] = []
    for item in items:
        state = item.get("activity_state", "recent")
        dot_col = GREEN if state == "active" else (YELLOW if state == "recent" else RED)
        tech_short = item.get("primary_language", "")[:2].upper()
        if item.get("primary_language") == "TypeScript":
            tech_short = "TS"
        elif item.get("primary_language") == "JavaScript":
            tech_short = "JS"
        elif item.get("primary_language") == "Python":
            tech_short = "PY"
        elif item.get("primary_language") == "HTML":
            tech_short = "HTML"
        segments.append((item["symbol"], item["name"].upper(), int(item.get("stars", 0)), dot_col, tech_short))

    # Measure each item exactly using actual rendered textlength at 2x
    seg_widths_2x: list[int] = []
    for sym, repo_name, stars, _, tech in segments:
        sym_w = int(measure_draw.textlength(sym, font=fonts["mono_md"]))
        repo_w = int(measure_draw.textlength(repo_name, font=fonts["mono_sm"]))
        star_w = int(measure_draw.textlength(f"★{stars}", font=fonts["mono_sm"]))
        tech_w = int(measure_draw.textlength(f"[{tech}]", font=fonts["mono_xs"]))
        sep_w = int(measure_draw.textlength("|", font=fonts["mono_sm"]))
        item_w = (13 + 10 + 10 + 8 + 20 + 20) * s + sym_w + repo_w + star_w + tech_w + sep_w
        seg_widths_2x.append(item_w)

    step_px = 6
    step_2x = step_px * s
    raw_ribbon_2x = sum(seg_widths_2x)
    rem = raw_ribbon_2x % step_2x
    ribbon_w_2x = raw_ribbon_2x + ((step_2x - rem) if rem else 0)

    # Paint single seamless ribbon at 2x resolution
    rib = Image.new("RGB", (ribbon_w_2x, h_out * s), hex_to_rgb(CARD))
    rdraw = ImageDraw.Draw(rib)
    cy = h_out * s // 2
    cursor_x = 0

    for idx, (sym, repo_name, stars, dot_col, tech) in enumerate(segments):
        cx = cursor_x + 14 * s
        rdraw.ellipse([cx, cy - 3.5 * s, cx + 7 * s, cy + 3.5 * s], fill=hex_to_rgb(dot_col))
        cx += 13 * s

        rdraw.text((cx, 15 * s), sym, font=fonts["mono_md"], fill=hex_to_rgb(dot_col))
        cx += int(rdraw.textlength(sym, font=fonts["mono_md"])) + 10 * s

        rdraw.text((cx, 15.5 * s), repo_name, font=fonts["mono_sm"], fill=hex_to_rgb(TEXT))
        cx += int(rdraw.textlength(repo_name, font=fonts["mono_sm"])) + 10 * s

        star_txt = f"★{stars}"
        rdraw.text((cx, 15.5 * s), star_txt, font=fonts["mono_sm"], fill=hex_to_rgb(YELLOW))
        cx += int(rdraw.textlength(star_txt, font=fonts["mono_sm"])) + 8 * s

        tech_txt = f"[{tech}]"
        rdraw.text((cx, 16 * s), tech_txt, font=fonts["mono_xs"], fill=hex_to_rgb(BLUE))
        cx += int(rdraw.textlength(tech_txt, font=fonts["mono_xs"])) + 20 * s

        rdraw.text((cx, 15 * s), "|", font=fonts["mono_sm"], fill=hex_to_rgb(BORDER))
        cursor_x += seg_widths_2x[idx]

    badge_w = 104
    track_w = w_out - badge_w - 8
    tiles_needed = math.ceil((track_w * s + ribbon_w_2x) / ribbon_w_2x) + 1
    tiled = Image.new("RGB", (ribbon_w_2x * tiles_needed, h_out * s), hex_to_rgb(CARD))
    for t in range(tiles_needed):
        tiled.paste(rib, (t * ribbon_w_2x, 0))

    frames_rgb: list[Image.Image] = []
    num_frames = ribbon_w_2x // step_2x
    stride = max(2, num_frames // 95) if num_frames > 110 else 1

    for f_idx in range(0, num_frames, stride):
        off_x = f_idx * step_2x
        frame = Image.new("RGB", (w_out * s, h_out * s), hex_to_rgb(BG))
        draw = ImageDraw.Draw(frame)

        # Rounded outer track card (#101419)
        draw.rounded_rectangle(
            [8 * s, 4 * s, (w_out - 8) * s, (h_out - 4) * s],
            radius=8 * s,
            fill=hex_to_rgb(CARD),
            outline=hex_to_rgb(BORDER),
            width=1 * s,
        )

        # Paste scrolling ticker slice cleanly into track zone (starts cleanly after badge at Frame 0!)
        slice_band = tiled.crop((off_x, 6 * s, off_x + (track_w - 4) * s, (h_out - 6) * s))
        frame.paste(slice_band, ((badge_w + 2) * s, 6 * s))

        # Left terminal badge + vertical separator
        draw.rounded_rectangle(
            [8 * s, 4 * s, (badge_w - 4) * s, (h_out - 4) * s],
            radius=8 * s,
            fill=hex_to_rgb("#112419"),
            outline=hex_to_rgb("#1E4D2D"),
            width=1 * s,
        )
        draw.text((22 * s, 15.5 * s), "▲ TAPE", font=fonts["mono_sm"], fill=hex_to_rgb(GREEN))

        # Re-stroke outer track border cleanly so pasted slice ends crisp inside frame
        draw.rounded_rectangle(
            [8 * s, 4 * s, (w_out - 8) * s, (h_out - 4) * s],
            radius=8 * s,
            outline=hex_to_rgb(BORDER),
            width=1 * s,
        )

        frames_rgb.append(frame.resize((w_out, h_out), Image.Resampling.LANCZOS))

    # Build palette anchored on full ribbon + badge colors so YELLOW/GREEN/RED/BLUE stay crisp
    palette_sample = Image.new("RGB", (w_out * 2, h_out), hex_to_rgb(CARD))
    palette_sample.paste(rib.crop((0, 0, min(ribbon_w_2x, w_out * 2), h_out)), (0, 0))
    palette_sample.paste(frames_rgb[0], (0, 0))
    pal_img = palette_sample.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    frames_p = [f.quantize(palette=pal_img, dither=Image.Dither.NONE) for f in frames_rgb]

    frames_p[0].save(
        assets_dir / "project-ticker.gif",
        save_all=True,
        append_images=frames_p[1:],
        duration=70,
        loop=0,
        optimize=True,
    )


def generate_all_assets(stats_path: Path, assets_dir: Path) -> None:
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    assets_dir.mkdir(parents=True, exist_ok=True)
    generate_status_dots(assets_dir)
    generate_header_svg(stats, assets_dir)
    generate_candlestick_gif(stats, assets_dir)
    generate_heatmap_svg(stats, assets_dir)
    generate_language_allocation_svg(stats, assets_dir)
    generate_company_profile_svg(stats, assets_dir)
    generate_activity_panel_svg(stats, assets_dir)
    generate_ticker_gif(stats, assets_dir)
    print(f"Generated dashboard SVG & GIF assets in {assets_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate dark-terminal SVG/GIF dashboard assets.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--assets-dir", type=Path, default=DEFAULT_ASSETS_DIR)
    args = parser.parse_args()
    generate_all_assets(args.data, args.assets_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
