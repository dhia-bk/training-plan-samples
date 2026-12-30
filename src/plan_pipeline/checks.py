"""Deterministic plan checks. Plain Python, no LLM.

The race day itself is judged only by the `race_day` rule; it is left out of the weekly
volume, growth, long-run, easy-share and taper rules (otherwise no half-marathon plan
that starts at 15-20 km/week can pass the 60% taper rule: 21.1 km > 0.6 x peak).
"""
from __future__ import annotations

from typing import Callable

from src.plan_pipeline.models import Day, Plan, Profile, Violation

MAX_GROWTH = 0.10
MAX_LONG_SHARE = 0.35
MIN_EASY_MINUTES_SHARE = 0.75
MAX_TAPER_SHARE = 0.60
MIN_EASY_PACE = 4.0  # min/km
RACE_TOLERANCE_KM = 0.1


def _training_days(days: list[Day]) -> list[Day]:
    return [d for d in days if d.type != "race"]


def weekly_km(plan: Plan) -> list[float]:
    """Weekly km without the race day."""
    return [round(sum(d.distance_km for d in _training_days(w.days)), 2) for w in plan.weeks]


def check_days_per_week(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    for w in plan.weeks:
        training = sum(1 for d in w.days if d.type != "rest")
        rest = 7 - training
        if training != profile.days_per_week:
            out.append(Violation(rule="days_per_week", week=w.week, actual=f"{training} training days",
                                 allowed=f"exactly {profile.days_per_week}"))
        if rest < 1:
            out.append(Violation(rule="rest_day", week=w.week, actual=f"{rest} rest days", allowed=">= 1"))
    return out


def check_weekly_growth(plan: Plan, profile: Profile) -> list[Violation]:
    """Each week vs the last normal (non-lighter) week, week 1 vs current volume."""
    out = []
    reference = profile.current_weekly_km
    for w, km in zip(plan.weeks, weekly_km(plan)):
        limit = round(reference * (1 + MAX_GROWTH), 2)
        if km > limit + 0.01:
            out.append(Violation(rule="weekly_growth", week=w.week, actual=f"{km:g} km",
                                 allowed=f"<= {limit:g} km (+10% on {reference:g})"))
        if not w.lighter_week:
            reference = km
    return out


def check_long_run_share(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    for w, km in zip(plan.weeks, weekly_km(plan)):
        for d in w.days:
            if d.type == "long" and km > 0 and d.distance_km > MAX_LONG_SHARE * km + 0.01:
                out.append(Violation(rule="long_run_share", week=w.week, day=d.day,
                                     actual=f"{d.distance_km:g} km ({d.distance_km / km:.0%} of {km:g})",
                                     allowed=f"<= {MAX_LONG_SHARE * km:.1f} km (35%)"))
    return out


def check_back_to_back_hard(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    flat = [(w.week, d) for w in plan.weeks for d in w.days]
    for (_, prev), (week, cur) in zip(flat, flat[1:]):
        if prev.intensity == "hard" and cur.intensity == "hard":
            out.append(Violation(rule="back_to_back_hard", week=week, day=cur.day,
                                 actual="hard day after a hard day", allowed="an easier day in between"))
    return out


def check_easy_share(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    for w in plan.weeks:
        days = _training_days(w.days)
        total = sum(d.duration_min for d in days)
        easy = sum(d.duration_min for d in days if d.intensity == "easy")
        if total and easy / total < MIN_EASY_MINUTES_SHARE:
            out.append(Violation(rule="easy_minutes_share", week=w.week,
                                 actual=f"{easy}/{total} min easy ({easy / total:.0%})", allowed=">= 75%"))
    return out


def check_taper(plan: Plan, profile: Profile) -> list[Violation]:
    kms = weekly_km(plan)
    peak, final = max(kms), kms[-1]
    if final > MAX_TAPER_SHARE * peak + 0.01:
        return [Violation(rule="taper", week=8, actual=f"{final:g} km (peak {peak:g})",
                          allowed=f"<= {MAX_TAPER_SHARE * peak:.1f} km (60% of peak)")]
    return []


def check_race_day(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    races = [(w.week, d) for w in plan.weeks for d in w.days if d.type == "race"]
    for week, d in races:
        if (week, d.day) != (8, 7):
            out.append(Violation(rule="race_day", week=week, day=d.day, actual="race here",
                                 allowed="only week 8 day 7"))
    last = plan.weeks[-1].days[-1]
    if last.type != "race":
        out.append(Violation(rule="race_day", week=8, day=7, actual=f"type {last.type}", allowed="type race"))
    elif abs(last.distance_km - profile.race_distance_km) > RACE_TOLERANCE_KM:
        out.append(Violation(rule="race_day", week=8, day=7, actual=f"{last.distance_km:g} km",
                             allowed=f"{profile.race_distance_km:g} km"))
    return out


def check_easy_pace(plan: Plan, profile: Profile) -> list[Violation]:
    out = []
    for w in plan.weeks:
        for d in w.days:
            if d.type == "easy" and d.distance_km > 0:
                pace = d.duration_min / d.distance_km
                if pace < MIN_EASY_PACE:
                    out.append(Violation(rule="easy_pace", week=w.week, day=d.day,
                                         actual=f"{pace:.2f} min/km", allowed=">= 4:00 min/km"))
    return out


RULES: dict[str, Callable[[Plan, Profile], list[Violation]]] = {
    "days_per_week": check_days_per_week,
    "weekly_growth": check_weekly_growth,
    "long_run_share": check_long_run_share,
    "back_to_back_hard": check_back_to_back_hard,
    "easy_minutes_share": check_easy_share,
    "taper": check_taper,
    "race_day": check_race_day,
    "easy_pace": check_easy_pace,
}


def run_checks(plan: Plan, profile: Profile) -> list[Violation]:
    return [v for rule in RULES.values() for v in rule(plan, profile)]
