#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
When the group talks: the weekday x hour grid, the group's daily rhythm, and the
time-of-day awards (night owl, early bird, weekend-only, ...).

Times are read as written in the input (Beijing time). A "day" here runs from
04:00 to 03:59 the next morning, so a message at 01:30 counts as a late night of
the previous day rather than an early start of the next one.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Callable, Dict, Iterable, List, Tuple

from .io import parse_ts

DAY_START_HOUR = 4
NIGHT_HOURS = range(0, 5)  # 00:00-04:59
MORNING_HOURS = range(5, 9)  # 05:00-08:59
WORK_HOURS = range(9, 18)  # 09:00-17:59, Monday to Friday
FOCUS_WINDOW = 3  # hours in the "most concentrated" window
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# Who can win a time award: enough messages and days that the numbers mean something.
MIN_MESSAGES = 100
MIN_ACTIVE_DAYS = 20
MIN_ELIGIBLE = 3  # below this, fall back to the more active half of the group
HEATMAP_MIN_MESSAGES = 20
BUSY_NIGHT_MESSAGES = 20  # a night counts as "busy" with this many messages after midnight  # users with fewer messages get no personal grid


def _clock(minutes_since_day_start: float) -> str:
    """Minutes since 04:00 -> "HH:MM" on the wall clock."""
    total = int(round(minutes_since_day_start)) + DAY_START_HOUR * 60
    total %= 24 * 60
    return f"{total // 60:02d}:{total % 60:02d}"


def _shares(grid: List[List[int]]) -> Dict[str, float]:
    total = sum(map(sum, grid)) or 1
    by_hour = [sum(grid[d][h] for d in range(7)) for h in range(24)]
    return {
        "night_share": sum(by_hour[h] for h in NIGHT_HOURS) / total,
        "morning_share": sum(by_hour[h] for h in MORNING_HOURS) / total,
        "work_share": sum(grid[d][h] for d in range(5) for h in WORK_HOURS) / total,
        "weekend_share": sum(map(sum, grid[5:])) / total,
    }


def _weekend_ratio(grid: List[List[int]], weekday_days: List[int]) -> float | None:
    """Messages per weekend day divided by messages per weekday (Mon-Fri) day."""
    wd_days, we_days = sum(weekday_days[:5]), sum(weekday_days[5:])
    wd = sum(map(sum, grid[:5]))
    we = sum(map(sum, grid[5:]))
    if not wd_days or not we_days or wd == 0:
        return None
    return (we / we_days) / (wd / wd_days)


def _focus(by_hour: List[int]) -> Tuple[int, float]:
    """Start hour and share of the busiest FOCUS_WINDOW consecutive hours (wrapping midnight)."""
    total = sum(by_hour) or 1
    best_start, best = 0, -1
    for start in range(24):
        s = sum(by_hour[(start + k) % 24] for k in range(FOCUS_WINDOW))
        if s > best:
            best_start, best = start, s
    return best_start, best / total


def _effective_hours(by_hour: List[int]) -> float:
    """exp(entropy): the number of hours the messages would fill if spread evenly."""
    total = sum(by_hour)
    if not total:
        return 0.0
    h = -sum((c / total) * math.log(c / total) for c in by_hour if c)
    return math.exp(h)


def _center_minute(by_hour: List[int]) -> float | None:
    """Mean time of day in minutes since 04:00 (using the middle of each hour)."""
    total = sum(by_hour)
    if not total:
        return None
    return sum(((h - DAY_START_HOUR) % 24 * 60 + 30) * c for h, c in enumerate(by_hour)) / total


def _iter_messages(messages: Iterable[Dict[str, Any]]):
    for msg in messages:
        uid = msg.get("sender_qq")
        if not uid or msg.get("msg_type") == "system":
            continue
        try:
            ts = parse_ts(msg.get("timestamp", ""))
        except Exception:
            continue
        yield int(uid), ts


def compute_time_rhythm(
    messages: List[Dict[str, Any]],
    nicknames: Dict[int, str] | None = None,
    min_messages: int = MIN_MESSAGES,
    min_active_days: int = MIN_ACTIVE_DAYS,
) -> Dict[str, Any]:
    """Build time_rhythm.json: group rhythm, per-user rhythm and the time awards."""
    nicknames = nicknames or {}

    group_grid = [[0] * 24 for _ in range(7)]
    user_grid: Dict[int, List[List[int]]] = defaultdict(lambda: [[0] * 24 for _ in range(7)])
    # logical day -> (first, last) minute since 04:00, for the group and for each user
    group_days: Dict[date, List[int]] = {}
    user_days: Dict[int, Dict[date, List[int]]] = defaultdict(dict)
    first_date: date | None = None
    last_date: date | None = None

    for uid, ts in _iter_messages(messages):
        d, h = ts.weekday(), ts.hour
        group_grid[d][h] += 1
        user_grid[uid][d][h] += 1

        shifted = ts - timedelta(hours=DAY_START_HOUR)
        lday = shifted.date()
        minute = shifted.hour * 60 + shifted.minute
        for days in (group_days, user_days[uid]):
            span = days.get(lday)
            if span is None:
                days[lday] = [minute, minute]
            else:
                span[0] = min(span[0], minute)
                span[1] = max(span[1], minute)

        cal = ts.date()
        first_date = cal if first_date is None or cal < first_date else first_date
        last_date = cal if last_date is None or cal > last_date else last_date

    if first_date is None or last_date is None:
        return {"day_start_hour": DAY_START_HOUR, "group": None, "users": {}, "awards": {}}

    # How many Mondays, Tuesdays, ... the period holds (for per-day averages)
    weekday_days = [0] * 7
    cur = first_date
    while cur <= last_date:
        weekday_days[cur.weekday()] += 1
        cur += timedelta(days=1)

    total = sum(map(sum, group_grid))
    by_hour = [sum(group_grid[d][h] for d in range(7)) for h in range(24)]
    wd_days, we_days = sum(weekday_days[:5]), sum(weekday_days[5:])
    hour_profile = {
        "weekday": [round(sum(group_grid[d][h] for d in range(5)) / max(wd_days, 1), 2) for h in range(24)],
        "weekend": [round(sum(group_grid[d][h] for d in range(5, 7)) / max(we_days, 1), 2) for h in range(24)],
    }
    weekday_avg = [round(sum(group_grid[d]) / max(weekday_days[d], 1), 1) for d in range(7)]
    peak_d, peak_h = max(((d, h) for d in range(7) for h in range(24)), key=lambda x: group_grid[x[0]][x[1]])
    quiet_h = min(range(24), key=lambda h: by_hour[h])
    days_total = sum(weekday_days)

    # Nights (00:00-04:59, filed under the evening before) and how much was said in each
    night_counts: Dict[date, int] = defaultdict(int)
    for _uid, ts in _iter_messages(messages):
        if ts.hour in NIGHT_HOURS:
            night_counts[(ts - timedelta(hours=DAY_START_HOUR)).date()] += 1
    wildest = max(night_counts.items(), key=lambda kv: (kv[1], kv[0])) if night_counts else None
    group_first = statistics.median(s[0] for s in group_days.values())
    group_last = statistics.median(s[1] for s in group_days.values())
    shares = _shares(group_grid)
    focus_start, focus_share = _focus(by_hour)

    group = {
        "total_messages": total,
        "heatmap": group_grid,
        "weekday_days": weekday_days,
        "weekday_avg": weekday_avg,
        "hour_profile": hour_profile,
        "peak_cell": {"weekday": peak_d, "hour": peak_h, "count": group_grid[peak_d][peak_h]},
        "quietest_hour": {"hour": quiet_h, "per_day": round(by_hour[quiet_h] / max(days_total, 1), 2)},
        "busiest_weekday": max(range(7), key=lambda d: weekday_avg[d]),
        "quietest_weekday": min(range(7), key=lambda d: weekday_avg[d]),
        "weekend_ratio": _round(_weekend_ratio(group_grid, weekday_days), 2),
        "night_share": round(shares["night_share"], 3),
        "morning_share": round(shares["morning_share"], 3),
        "work_share": round(shares["work_share"], 3),
        "weekend_share": round(shares["weekend_share"], 3),
        "median_first": _clock(group_first),
        "median_last": _clock(group_last),
        "wildest_night": {"date": wildest[0].isoformat(), "count": wildest[1]} if wildest else None,
        "busy_nights": sum(1 for c in night_counts.values() if c >= BUSY_NIGHT_MESSAGES),
        "silent_days": days_total - len(group_days),
        "focus": {"start_hour": focus_start, "share": round(focus_share, 3)},
        "center_minute": _round(_center_minute(by_hour), 1),  # mean time of day, minutes since 04:00
    }

    # --- per user ---
    users_out: Dict[str, Dict[str, Any]] = {}
    rows: List[Dict[str, Any]] = []
    for uid, grid in user_grid.items():
        count = sum(map(sum, grid))
        days = user_days[uid]
        u_by_hour = [sum(grid[d][h] for d in range(7)) for h in range(24)]
        u_shares = _shares(grid)
        f_start, f_share = _focus(u_by_hour)
        first = statistics.median(s[0] for s in days.values())
        last = statistics.median(s[1] for s in days.values())
        center = _center_minute(u_by_hour)
        night_start = (24 - DAY_START_HOUR) * 60  # 00:00 in minutes since 04:00
        late_nights = sum(1 for s in days.values() if s[1] >= night_start)
        early_mornings = sum(1 for s in days.values() if (s[0] + DAY_START_HOUR * 60) < 9 * 60)
        # Per-day average for each weekday, and how much it swings (coefficient of variation)
        per_weekday = [sum(grid[d]) / max(weekday_days[d], 1) for d in range(7)]
        mean_wd = sum(per_weekday) / 7
        weekday_cv = (statistics.pstdev(per_weekday) / mean_wd) if mean_wd else None
        row = {
            "user_id": uid,
            "weekday_cv": weekday_cv,
            "message_count": count,
            "active_days": len(days),
            "weekend_ratio": _weekend_ratio(grid, weekday_days),
            "median_first_minute": first,
            "median_last_minute": last,
            "late_nights": late_nights,
            "early_mornings": early_mornings,
            "center_minute": center,
            "focus_start": f_start,
            "focus_share": f_share,
            "effective_hours": _effective_hours(u_by_hour),
            "peak_hour": max(range(24), key=lambda h: u_by_hour[h]),
            "peak_share": max(u_by_hour) / count,
            **u_shares,
        }
        rows.append(row)
        users_out[str(uid)] = {
            "message_count": count,
            "active_days": len(days),
            "heatmap": grid if count >= HEATMAP_MIN_MESSAGES else None,
            "weekend_ratio": _round(row["weekend_ratio"], 2),
            "night_share": round(u_shares["night_share"], 3),
            "morning_share": round(u_shares["morning_share"], 3),
            "work_share": round(u_shares["work_share"], 3),
            "median_first": _clock(first),
            "median_last": _clock(last),
            "late_nights": late_nights,
            "early_mornings": early_mornings,
            "weekday_cv": _round(weekday_cv, 3),
            "center": _clock(center) if center is not None else None,
            "center_minute": _round(center, 1),
            "peak_hour": row["peak_hour"],
            "focus": {"start_hour": f_start, "share": round(f_share, 3)},
            "effective_hours": round(row["effective_hours"], 1),
        }

    eligible = [r for r in rows if r["message_count"] >= min_messages and r["active_days"] >= min_active_days]
    if len(eligible) < MIN_ELIGIBLE:
        by_count = sorted(rows, key=lambda r: -r["message_count"])
        eligible = by_count[: max(MIN_ELIGIBLE, len(by_count) // 2)]
    eligible_ids = {r["user_id"] for r in eligible}
    for uid_str, u in users_out.items():
        u["eligible"] = int(uid_str) in eligible_ids

    awards = _awards(eligible, nicknames)

    return {
        "day_start_hour": DAY_START_HOUR,
        "weekday_names": WEEKDAY_NAMES,
        "eligibility": {"min_messages": min_messages, "min_active_days": min_active_days},
        "group": group,
        "users": users_out,
        "awards": awards,
    }


def _round(x: float | None, nd: int) -> float | None:
    return None if x is None else round(x, nd)


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _awards(rows: List[Dict[str, Any]], nicknames: Dict[int, str]) -> Dict[str, List[Dict[str, Any]]]:
    """Top 3 per award. Each entry: userId, nickname, value (headline), detail (second line)
    and short (a few characters, for runner-up rows)."""

    def ranked(
        score: Callable[[Dict[str, Any]], float | None],
        value: Callable[[Dict[str, Any]], str],
        detail: Callable[[Dict[str, Any]], str],
        short: Callable[[Dict[str, Any]], str],
        keep: Callable[[Dict[str, Any]], bool] = lambda r: True,
        top: int = 3,
    ) -> List[Dict[str, Any]]:
        scored = [(r, score(r)) for r in rows if keep(r)]
        scored = [(r, s) for r, s in scored if s is not None and math.isfinite(s)]
        scored.sort(key=lambda x: (-x[1], -x[0]["message_count"]))
        return [
            {
                "userId": r["user_id"],
                "nickname": nicknames.get(r["user_id"]) or str(r["user_id"]),
                "value": value(r),
                "detail": detail(r),
                "short": short(r),
            }
            for r, _ in scored[:top]
        ]

    ratio = lambda r: r["weekend_ratio"]  # noqa: E731
    return {
        # Largest share of active days that run past midnight
        "nightOwl": ranked(
            lambda r: r["late_nights"] / r["active_days"],
            lambda r: f"{r['late_nights']} 个夜晚聊过零点",
            lambda r: f"占活跃日的 {_pct(r['late_nights'] / r['active_days'])}，{_pct(r['night_share'])} 的消息发在 0–5 点",
            lambda r: _pct(r["late_nights"] / r["active_days"]),
            keep=lambda r: r["late_nights"] > 0,
        ),
        # Largest share of active days that start before 09:00
        "earlyBird": ranked(
            lambda r: r["early_mornings"] / r["active_days"],
            lambda r: f"{r['early_mornings']} 个早晨 9 点前就冒泡",
            lambda r: f"占活跃日的 {_pct(r['early_mornings'] / r['active_days'])}，{_pct(r['morning_share'])} 的消息发在 5–9 点",
            lambda r: _pct(r["early_mornings"] / r["active_days"]),
            keep=lambda r: r["early_mornings"] > 0,
        ),
        # Much livelier at weekends
        "weekendWarrior": ranked(
            lambda r: ratio(r),
            lambda r: f"周末日均是工作日的 {ratio(r):.1f} 倍",
            lambda r: f"{_pct(r['weekend_share'])} 的消息发在周末",
            lambda r: f"{ratio(r):.1f}×",
            keep=lambda r: ratio(r) is not None and ratio(r) > 1.15,
        ),
        # Much livelier on weekdays
        "weekdayWarrior": ranked(
            lambda r: 1 / ratio(r) if ratio(r) else None,
            lambda r: f"工作日日均是周末的 {1 / ratio(r):.1f} 倍",
            lambda r: f"{_pct(r['weekend_share'])} 的消息发在周末",
            lambda r: f"{1 / ratio(r):.1f}×",
            keep=lambda r: ratio(r) is not None and 0 < ratio(r) < 0.87,
        ),
        # Every day of the week alike
        "steady": ranked(
            lambda r: -r["weekday_cv"] if r["weekday_cv"] is not None else None,
            lambda r: f"一周七天日均只差 ±{_pct(r['weekday_cv'])}",
            lambda r: f"周末 ÷ 工作日 = {ratio(r):.2f}" if ratio(r) else f"全年活跃 {r['active_days']} 天",
            lambda r: f"±{_pct(r['weekday_cv'])}",
        ),
        # Most messages in office hours
        "slacker": ranked(
            lambda r: r["work_share"],
            lambda r: f"{_pct(r['work_share'])} 发在工作日 9–18 点",
            lambda r: f"最常出没于 {r['peak_hour']}:00",
            lambda r: _pct(r["work_share"]),
        ),
        # Most concentrated in one 3-hour window
        "clockwork": ranked(
            lambda r: r["focus_share"],
            lambda r: f"{_pct(r['focus_share'])} 集中在 {r['focus_start']}–{(r['focus_start'] + FOCUS_WINDOW) % 24} 点",
            lambda r: f"最常出没于 {r['peak_hour']}:00",
            lambda r: _pct(r["focus_share"]),
        ),
        # Spread most evenly over the day
        "allDay": ranked(
            lambda r: r["effective_hours"],
            lambda r: f"活跃时段铺满约 {r['effective_hours']:.0f} 个小时",
            lambda r: f"最忙的一小时也只占 {_pct(r['peak_share'])}",
            lambda r: f"{r['effective_hours']:.0f} 小时",
        ),
    }
