#!/usr/bin/env python3
"""Fetch and verify live GitHub profile, repository, language, event, and contribution data."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT_PATH = ROOT_DIR / "data" / "profile-stats.json"

KNOWN_TICKERS: dict[str, str] = {
    "student-score-predictor": "STUDE",
    "chhand": "CHHAN",
    "lernaut": "LERNA",
    "ai-teacher": "AITEA",
    "spam-guard": "SPAMG",
    "landguard": "LANDG",
    "slopeshield": "SLOPE",
    "smart-parking-counter": "SPARK",
}

LANGUAGE_COLORS: dict[str, str] = {
    "TypeScript": "#3988D4",
    "JavaScript": "#F0DB4F",
    "Python": "#32D05B",
    "CSS": "#AB87C4",
    "HTML": "#FA514E",
    "C++": "#3988D4",
    "C": "#929BA7",
    "Shell & Scripts": "#929BA7",
    "Batchfile": "#929BA7",
    "PowerShell": "#3988D4",
    "Shell": "#32D05B",
}


class GitHubFetchError(RuntimeError):
    """Raised when required GitHub data cannot be retrieved cleanly."""


def _build_headers(token: str | None, accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "User-Agent": "aiyaniqbal-terminal-profile/1.0",
        "Accept": accept,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def http_get_bytes(url: str, headers: dict[str, str], retries: int = 3, timeout: int = 20) -> bytes:
    """GET bytes with polite retry and GitHub rate-limit awareness."""
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            remaining = exc.headers.get("X-RateLimit-Remaining")
            if exc.code in (403, 429) and remaining == "0":
                reset_ts = exc.headers.get("X-RateLimit-Reset", "unknown")
                raise GitHubFetchError(f"GitHub API rate limit exceeded (resets at {reset_ts}) on {url}") from exc
            if exc.code == 404:
                raise
            if attempt < retries - 1 and exc.code >= 500:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise GitHubFetchError(f"Network error fetching {url}: {exc}") from exc
    raise GitHubFetchError(f"Failed to fetch {url}: {last_err}")


def http_get_json(url: str, token: str | None) -> Any:
    raw = http_get_bytes(url, _build_headers(token))
    return json.loads(raw.decode("utf-8"))


def fetch_all_repos(username: str, token: str | None) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        url = f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=pushed&page={page}"
        chunk = http_get_json(url, token)
        if not isinstance(chunk, list) or not chunk:
            break
        repos.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return repos


def parse_contributions_html(html_text: str) -> list[dict[str, Any]]:
    """Parse GitHub's contributions HTML fragment and tooltips into sorted daily records."""
    cells: dict[str, dict[str, Any]] = {}
    for match in re.finditer(r"<td\b([^>]*)>", html_text):
        attrs = match.group(1)
        date_m = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', attrs)
        level_m = re.search(r'data-level="(\d+)"', attrs)
        id_m = re.search(r'id="([^"]+)"', attrs)
        if not date_m:
            continue
        key = id_m.group(1) if id_m else date_m.group(1)
        cells[key] = {
            "date": date_m.group(1),
            "level": int(level_m.group(1)) if level_m else 0,
            "count": 0,
        }

    for match in re.finditer(r'<tool-tip[^>]*for="([^"]+)"[^>]*>(.*?)</tool-tip>', html_text, re.S):
        cid = match.group(1)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", match.group(2))).strip()
        if cid in cells:
            if "No contributions" in text:
                cells[cid]["count"] = 0
            else:
                num_m = re.match(r"(\d+)\s+contribution", text)
                if num_m:
                    cells[cid]["count"] = int(num_m.group(1))

    days = sorted(cells.values(), key=lambda d: d["date"])
    return days


def fetch_contributions_via_graphql(username: str, token: str) -> list[dict[str, Any]] | None:
    """Use GitHub GraphQL contributionCalendar when a token is available; returns None on failure."""
    if not token:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            **_build_headers(token, accept="application/json"),
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        weeks = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        days: list[dict[str, Any]] = []
        for week in weeks:
            for d in week["contributionDays"]:
                days.append(
                    {
                        "date": d["date"],
                        "count": int(d["contributionCount"]),
                        "level": level_map.get(d["contributionLevel"], 0),
                    }
                )
        return sorted(days, key=lambda x: x["date"])
    except Exception:
        return None


def compute_streaks(days: list[dict[str, Any]], as_of: date) -> dict[str, Any]:
    """Compute strict consecutive calendar-day streaks (never counting gaps as streaks)."""
    if not days:
        return {
            "current_streak_days": 0,
            "best_streak_days": 0,
            "best_streak_start": None,
            "best_streak_end": None,
            "last_active_date": None,
        }

    count_by_date = {date.fromisoformat(d["date"]): int(d["count"]) for d in days}
    active_dates = sorted(dt for dt, cnt in count_by_date.items() if cnt > 0)
    last_active = active_dates[-1].isoformat() if active_dates else None

    # Best consecutive calendar-day streak over fetched history
    best_len = 0
    best_start: date | None = None
    best_end: date | None = None
    cur_len = 0
    cur_start: date | None = None
    prev_dt: date | None = None
    for dt in active_dates:
        if prev_dt is not None and (dt - prev_dt).days == 1:
            cur_len += 1
        else:
            cur_len = 1
            cur_start = dt
        if cur_len > best_len:
            best_len = cur_len
            best_start = cur_start
            best_end = dt
        prev_dt = dt

    # Current streak: starts on as_of if >0, else on as_of - 1 if >0 (day still open), else 0
    cursor = as_of
    if count_by_date.get(cursor, 0) <= 0:
        yesterday = as_of - timedelta(days=1)
        if count_by_date.get(yesterday, 0) > 0:
            cursor = yesterday
        else:
            cursor = None  # Streak broken

    current_streak = 0
    while cursor is not None and count_by_date.get(cursor, 0) > 0:
        current_streak += 1
        cursor -= timedelta(days=1)

    return {
        "current_streak_days": current_streak,
        "best_streak_days": best_len,
        "best_streak_start": best_start.isoformat() if best_start else None,
        "best_streak_end": best_end.isoformat() if best_end else None,
        "last_active_date": last_active,
    }


def build_weekly_candles(days: list[dict[str, Any]], weeks_count: int = 26) -> dict[str, Any]:
    """Group calendar days into Sunday-start weeks and compute documented momentum OHLC + volume."""
    if not days:
        return {"weeks": [], "candles": []}

    parsed = sorted(days, key=lambda d: d["date"])
    day_lookup = {d["date"]: d for d in parsed}
    first_dt = date.fromisoformat(parsed[0]["date"])
    last_dt = date.fromisoformat(parsed[-1]["date"])

    # Align to Sunday-start GitHub calendar weeks
    end_week_sun = last_dt - timedelta(days=(last_dt.weekday() + 1) % 7)
    start_week_sun = end_week_sun - timedelta(days=7 * (weeks_count - 1))

    # Build all weeks from first Sunday to end_week_sun so pre-26W momentum seeds week 1
    first_sun = first_dt - timedelta(days=(first_dt.weekday() + 1) % 7)
    all_weeks: list[list[dict[str, Any]]] = []
    cur = first_sun
    while cur <= end_week_sun:
        week_days = []
        for offset in range(7):
            d_obj = cur + timedelta(days=offset)
            d_iso = d_obj.isoformat()
            entry = day_lookup.get(d_iso, {"date": d_iso, "count": 0, "level": 0})
            week_days.append(
                {
                    "date": d_iso,
                    "count": int(entry["count"]),
                    "level": int(entry["level"]),
                    "in_range": d_obj <= last_dt and d_obj >= first_dt,
                }
            )
        all_weeks.append(week_days)
        cur += timedelta(days=7)

    decay = 0.80
    momentum = 0.0
    candles_26w: list[dict[str, Any]] = []
    weeks_26w: list[dict[str, Any]] = []

    for week_days in all_weeks:
        week_start_iso = week_days[0]["date"]
        week_vol = sum(d["count"] for d in week_days)
        open_val = momentum
        close_val = decay * open_val + week_vol
        max_daily = max((d["count"] for d in week_days), default=0)
        zero_days = sum(1 for d in week_days if d["count"] == 0)

        high_val = max(open_val, close_val) + 0.35 * max_daily
        low_drag = 0.12 * zero_days * (0.25 if close_val >= open_val else 0.35)
        low_val = max(0.0, min(open_val, close_val) - low_drag)

        if week_start_iso >= start_week_sun.isoformat():
            direction = "up" if close_val > open_val + 1e-6 else ("down" if close_val < open_val - 1e-6 else "flat")
            candles_26w.append(
                {
                    "week_start": week_start_iso,
                    "week_end": week_days[-1]["date"],
                    "open": round(open_val, 2),
                    "high": round(high_val, 2),
                    "low": round(low_val, 2),
                    "close": round(close_val, 2),
                    "volume": week_vol,
                    "direction": direction,
                }
            )
            weeks_26w.append(
                {
                    "week_start": week_start_iso,
                    "total": week_vol,
                    "days": week_days,
                }
            )
        momentum = close_val

    return {"weeks": weeks_26w, "candles": candles_26w}


def ticker_for_repo(name: str, used: set[str]) -> str:
    key = name.lower()
    if key in KNOWN_TICKERS and KNOWN_TICKERS[key] not in used:
        sym = KNOWN_TICKERS[key]
        used.add(sym)
        return sym
    clean = re.sub(r"[^A-Za-z0-9]", "", name).upper()
    base = (clean or "REPO")[:5].ljust(3, "X")
    candidate = base
    idx = 1
    while candidate in used:
        candidate = f"{base[:4]}{idx}"
        idx += 1
    used.add(candidate)
    return candidate


def short_tech_label(primary_lang: str | None, repo_langs: dict[str, int]) -> str:
    if repo_langs:
        ordered = [lang for lang, _ in sorted(repo_langs.items(), key=lambda kv: (-kv[1], kv[0]))]
        abbr_map = {"TypeScript": "TypeScript", "JavaScript": "JavaScript", "Python": "Python", "HTML": "HTML", "CSS": "CSS"}
        top = [abbr_map.get(l, l) for l in ordered[:2]]
        return " / ".join(top)
    return primary_lang or "Markdown"


def classify_sector_badge(languages: list[dict[str, Any]], repos: list[dict[str, Any]]) -> str:
    top_names = [l["name"] for l in languages[:3]]
    abbr = {"TypeScript": "TS", "JavaScript": "JS", "Python": "PY", "C++": "C++", "C": "C", "HTML": "HTML", "CSS": "CSS"}
    lang_tag = "/".join(abbr.get(n, n[:3].upper()) for n in top_names if n != "Shell & Scripts")
    has_ai_ml = any(
        any(kw in ((r.get("description") or "") + " " + " ".join(r.get("topics") or [])).lower() for kw in ("ml", "machine learning", "ai", "regression", "rag"))
        for r in repos
    )
    if has_ai_ml:
        return f"FULL-STACK · AI/ML · {lang_tag or 'DEV'}"
    return f"SOFTWARE · {lang_tag or 'DEV'}"


def extract_verified_linkedin(user: dict[str, Any], social_accounts: list[dict[str, Any]], readme_text: str) -> str | None:
    for item in social_accounts:
        url = str(item.get("url") or "")
        if "linkedin.com/in/" in url.lower():
            return url
    blog = str(user.get("blog") or "")
    if "linkedin.com/in/" in blog.lower():
        return blog
    match = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?", readme_text, re.I)
    if match:
        return match.group(0)
    return None


def load_raw_bundle(raw_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, int]], list[dict[str, Any]], list[dict[str, Any]], str, str, bytes]:
    user = json.loads((raw_dir / "user.json").read_text(encoding="utf-8"))
    repos = json.loads((raw_dir / "repos.json").read_text(encoding="utf-8"))
    langs = json.loads((raw_dir / "languages.json").read_text(encoding="utf-8"))
    events = json.loads((raw_dir / "events.json").read_text(encoding="utf-8"))
    social_raw = json.loads((raw_dir / "social.json").read_text(encoding="utf-8"))
    social = social_raw if isinstance(social_raw, list) else []
    contrib_html = (raw_dir / "contributions.html").read_text(encoding="utf-8")
    readme_path = raw_dir / "existing_profile_readme.md"
    readme_text = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    avatar_path = raw_dir / "avatar.png"
    avatar_bytes = avatar_path.read_bytes() if avatar_path.exists() else b""
    return user, repos, langs, events, social, contrib_html, readme_text, avatar_bytes


def fetch_and_build(username: str, token: str | None, from_raw: Path | None = None) -> dict[str, Any]:
    if from_raw is not None:
        user, repos, langs_by_repo, events, social_accounts, contrib_html, readme_text, avatar_bytes = load_raw_bundle(from_raw)
        days = parse_contributions_html(contrib_html)
    else:
        user = http_get_json(f"https://api.github.com/users/{username}", token)
        repos = fetch_all_repos(username, token)

        langs_by_repo: dict[str, dict[str, int]] = {}
        for repo in repos:
            if not repo.get("fork"):
                try:
                    langs_by_repo[repo["name"]] = http_get_json(repo["languages_url"], token)
                except Exception:
                    langs_by_repo[repo["name"]] = {}

        try:
            events_raw = http_get_json(f"https://api.github.com/users/{username}/events/public?per_page=100", token)
            events = events_raw if isinstance(events_raw, list) else []
        except Exception:
            events = []

        try:
            social_raw = http_get_json(f"https://api.github.com/users/{username}/social_accounts", token)
            social_accounts = social_raw if isinstance(social_raw, list) else []
        except Exception:
            social_accounts = []

        readme_text = ""
        try:
            readme_json = http_get_json(f"https://api.github.com/repos/{username}/{username}/readme", token)
            if isinstance(readme_json, dict) and readme_json.get("content"):
                readme_text = base64.b64decode(readme_json["content"]).decode("utf-8", errors="replace")
        except Exception:
            readme_text = ""

        days = fetch_contributions_via_graphql(username, token) or []
        if not days:
            contrib_html = http_get_bytes(
                f"https://github.com/users/{username}/contributions",
                {"User-Agent": "aiyaniqbal-terminal-profile/1.0"},
            ).decode("utf-8", errors="replace")
            days = parse_contributions_html(contrib_html)

        avatar_bytes = b""
        avatar_url = user.get("avatar_url")
        if avatar_url:
            sep = "&" if "?" in avatar_url else "?"
            try:
                avatar_bytes = http_get_bytes(f"{avatar_url}{sep}s=240", {"User-Agent": "aiyaniqbal-terminal-profile/1.0"})
            except Exception:
                avatar_bytes = b""

    as_of_iso = days[-1]["date"] if days else datetime.now(timezone.utc).date().isoformat()
    as_of_dt = date.fromisoformat(as_of_iso)

    # Non-fork public projects (exclude profile README repo named identical to username from holdings table)
    project_repos = [
        r
        for r in repos
        if not r.get("fork") and r.get("name", "").lower() != username.lower()
    ]
    project_repos.sort(
        key=lambda r: (
            -(int(r.get("stargazers_count", 0))),
            -(datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")).timestamp() if r.get("pushed_at") else 0),
        )
    )

    used_symbols: set[str] = set()
    holdings: list[dict[str, Any]] = []
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos if not r.get("fork"))

    for r in project_repos:
        name = r["name"]
        symbol = ticker_for_repo(name, used_symbols)
        pushed_at = r.get("pushed_at") or r.get("updated_at")
        pushed_date_str = pushed_at[:10] if pushed_at else as_of_iso
        days_since_push = (as_of_dt - date.fromisoformat(pushed_date_str)).days

        if days_since_push <= 21:
            activity_state = "active"
            activity_label = f"Active ({days_since_push}d)"
        elif days_since_push <= 60:
            activity_state = "recent"
            activity_label = f"Recent ({days_since_push}d)"
        else:
            activity_state = "quiet"
            activity_label = f"Quiet ({days_since_push}d)"

        holdings.append(
            {
                "symbol": symbol,
                "name": name,
                "full_name": r.get("full_name"),
                "url": r.get("html_url"),
                "description": r.get("description") or "",
                "primary_language": r.get("language") or "Unknown",
                "technology": short_tech_label(r.get("language"), langs_by_repo.get(name, {})),
                "stars": int(r.get("stargazers_count", 0)),
                "forks": int(r.get("forks_count", 0)),
                "pushed_at": pushed_at,
                "pushed_date": pushed_date_str,
                "days_since_push": days_since_push,
                "activity_state": activity_state,
                "activity_label": activity_label,
                "topics": r.get("topics") or [],
            }
        )

    # Aggregate repository language byte counts accurately
    raw_lang_totals: dict[str, int] = defaultdict(int)
    for repo_name, repo_langs in langs_by_repo.items():
        if isinstance(repo_langs, dict):
            for lang, byte_count in repo_langs.items():
                if isinstance(byte_count, int) and byte_count > 0:
                    raw_lang_totals[lang] += byte_count

    total_lang_bytes = sum(raw_lang_totals.values())
    sorted_raw = sorted(raw_lang_totals.items(), key=lambda kv: (-kv[1], kv[0]))

    languages_list: list[dict[str, Any]] = []
    other_bytes = 0
    for lang, b in sorted_raw:
        pct = (b / total_lang_bytes * 100.0) if total_lang_bytes > 0 else 0.0
        if len(languages_list) < 5 or pct >= 1.0:
            languages_list.append(
                {
                    "name": lang,
                    "bytes": b,
                    "percentage": round(pct, 2),
                    "color": LANGUAGE_COLORS.get(lang, "#3988D4"),
                }
            )
        else:
            other_bytes += b
    if other_bytes > 0 and total_lang_bytes > 0:
        languages_list.append(
            {
                "name": "Shell & Scripts",
                "bytes": other_bytes,
                "percentage": round(other_bytes / total_lang_bytes * 100.0, 2),
                "color": "#929BA7",
            }
        )

    # 26-week calendar, candles, and exact contribution metrics
    weekly_data = build_weekly_candles(days, weeks_count=26)
    days_26w = [d for week in weekly_data["weeks"] for d in week["days"] if d.get("in_range", True)]
    contribs_26w = sum(d["count"] for d in days_26w)
    active_days_26w = sum(1 for d in days_26w if d["count"] > 0)

    year_prefix = str(as_of_dt.year)
    contribs_this_year = sum(d["count"] for d in days if d["date"].startswith(year_prefix))
    contribs_last_year = sum(d["count"] for d in days)

    start_last_30 = (as_of_dt - timedelta(days=29)).isoformat()
    start_prev_30 = (as_of_dt - timedelta(days=59)).isoformat()
    end_prev_30 = (as_of_dt - timedelta(days=30)).isoformat()

    contribs_last_30d = sum(d["count"] for d in days if start_last_30 <= d["date"] <= as_of_iso)
    contribs_prev_30d = sum(d["count"] for d in days if start_prev_30 <= d["date"] <= end_prev_30)
    delta_30d = contribs_last_30d - contribs_prev_30d
    delta_30d_pct = round((delta_30d / contribs_prev_30d) * 100.0, 1) if contribs_prev_30d > 0 else None

    streaks = compute_streaks(days, as_of_dt)
    active_dates_all = [d["date"] for d in days if d["count"] > 0]
    active_start = active_dates_all[0] if active_dates_all else as_of_iso
    active_end = active_dates_all[-1] if active_dates_all else as_of_iso
    active_span_days = (date.fromisoformat(active_end) - date.fromisoformat(active_start)).days + 1 if active_dates_all else 0

    latest_candle = weekly_data["candles"][-1] if weekly_data["candles"] else {"close": 0.0, "volume": 0}

    # Summarize recent public PushEvents / CreateEvents for Developer Activity panel
    recent_pushes: list[dict[str, Any]] = []
    event_counts_by_repo: dict[str, int] = defaultdict(int)
    for ev in events:
        ev_type = ev.get("type", "")
        repo_full = (ev.get("repo") or {}).get("name", "")
        if ev_type in ("PushEvent", "CreateEvent", "PullRequestEvent"):
            event_counts_by_repo[repo_full] += 1
            if len(recent_pushes) < 5:
                payload = ev.get("payload") or {}
                head_sha = str(payload.get("head") or "")[:7]
                recent_pushes.append(
                    {
                        "type": ev_type.replace("Event", "").upper(),
                        "repo": repo_full.split("/")[-1],
                        "full_name": repo_full,
                        "url": f"https://github.com/{repo_full}" if repo_full else f"https://github.com/{username}",
                        "created_at": ev.get("created_at", "")[:10],
                        "timestamp": ev.get("created_at", ""),
                        "sha": head_sha,
                    }
                )

    sector_badge = classify_sector_badge(languages_list, project_repos)
    linkedin_url = extract_verified_linkedin(user, social_accounts, readme_text)
    avatar_mime = "image/png"
    if avatar_bytes.startswith(b"\xff\xd8\xff"):
        avatar_mime = "image/jpeg"
    elif avatar_bytes.startswith(b"RIFF") and b"WEBP" in avatar_bytes[:16]:
        avatar_mime = "image/webp"
    avatar_data_uri = (
        f"data:{avatar_mime};base64,{base64.b64encode(avatar_bytes).decode('ascii')}"
        if avatar_bytes
        else ""
    )

    stats: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of_date": as_of_iso,
        "profile": {
            "username": user.get("login", username),
            "name": user.get("name") or "Aiyan Iqbal",
            "role": "Computer Science Engineering Student",
            "headline": "Computer Science Engineering Student | Building Software, AI & ML Projects",
            "url": user.get("html_url") or f"https://github.com/{username}",
            "avatar_url": user.get("avatar_url") or "",
            "avatar_data_uri": avatar_data_uri,
            "followers": int(user.get("followers", 0)),
            "following": int(user.get("following", 0)),
            "public_repos": int(user.get("public_repos", len(repos))),
            "project_repos_count": len(project_repos),
            "total_stars": total_stars,
            "created_at": (user.get("created_at") or "")[:10],
            "sector_badge": sector_badge,
            "linkedin_url": linkedin_url,
        },
        "metrics": {
            "contributions_last_year": contribs_last_year,
            "contributions_this_year": contribs_this_year,
            "contributions_26w": contribs_26w,
            "active_days_26w": active_days_26w,
            "contributions_last_30d": contribs_last_30d,
            "contributions_prev_30d": contribs_prev_30d,
            "delta_30d": delta_30d,
            "delta_30d_pct": delta_30d_pct,
            "momentum_index": latest_candle["close"],
            "active_period_start": active_start,
            "active_period_end": active_end,
            "active_span_days": active_span_days,
            "total_language_bytes": total_lang_bytes,
            **streaks,
        },
        "holdings": holdings,
        "languages": languages_list,
        "calendar_26w": weekly_data["weeks"],
        "candles_26w": weekly_data["candles"],
        "recent_activity": recent_pushes,
        "recent_event_repo_counts": [
            {"repo": k.split("/")[-1], "full_name": k, "events": v}
            for k, v in sorted(event_counts_by_repo.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        ],
    }
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch verified GitHub metrics for profile terminal dashboard.")
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", "aiyaniqbal"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT_PATH)
    parser.add_argument("--from-raw", type=Path, default=None, help="Optional directory of pre-downloaded raw files for offline testing.")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or None
    try:
        stats = fetch_and_build(args.username, token=token, from_raw=args.from_raw)
    except GitHubFetchError as exc:
        print(f"[WARN] {exc}", file=sys.stderr)
        if args.output.exists():
            print(f"[INFO] Preserving existing snapshot at {args.output}", file=sys.stderr)
            return 0
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    new_comparable = {k: v for k, v in stats.items() if k != "generated_at"}
    if args.output.exists():
        try:
            old_stats = json.loads(args.output.read_text(encoding="utf-8"))
            old_comparable = {k: v for k, v in old_stats.items() if k != "generated_at"}
            if old_comparable == new_comparable:
                print(f"No verified GitHub metric changes detected; keeping {args.output} unchanged.")
                return 0
        except Exception:
            pass

    args.output.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(f"Wrote verified profile snapshot to {args.output}")
    print(
        f"  user={stats['profile']['username']} repos={stats['profile']['public_repos']} "
        f"stars={stats['profile']['total_stars']} 1y_contribs={stats['metrics']['contributions_last_year']} "
        f"langs={len(stats['languages'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
