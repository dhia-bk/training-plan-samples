"""Prompts for the planner and repair agents."""
from __future__ import annotations

from src.plan_pipeline.models import Profile, Violation

PLANNER_SYSTEM = """You are a running coach who writes 8-week training plans.
Return the plan through the structured output tool only.

Every week has exactly 7 days (day 1 = Monday ... day 7 = Sunday).
Each day: type (rest/easy/long/tempo/intervals/race), distance_km, duration_min,
intensity (rest/easy/moderate/hard), and a one-line description.
Rest days have distance 0, duration 0, intensity "rest".

Coaching rules the plan must respect:
- Training (non-rest) days per week equal the athlete's days per week; at least one rest day each week.
- Weekly km grows at most 10% over the previous normal week (week 1 at most 10% over current volume).
  A planned lighter week is allowed: mark it lighter_week=true.
- The long run is at most 35% of that week's km.
- Never two hard days back to back (including Sunday into Monday).
- At least 75% of each week's minutes are at easy intensity.
- Week 8 is a taper: its training km (excluding the race itself) is at most 60% of the peak week's km.
- The race is day 7 of week 8, type "race", at exactly the goal distance.
- Easy runs are never faster than 4:00 min/km (duration_min >= 4 x distance_km).
- The race day is not counted in weekly volume, intensity or growth checks."""


def planner_user(profile: Profile) -> str:
    target = f"\nTarget time: {profile.target_time_min:g} min" if profile.target_time_min else ""
    return (
        f"Athlete: {profile.name}\nGoal: {profile.goal} ({profile.race_distance_km:g} km race)"
        f"{target}\nAge: {profile.age}\nTraining days per week: {profile.days_per_week}\n"
        f"Current weekly volume: {profile.current_weekly_km:g} km\nNotes: {profile.notes}\n\n"
        "Write the 8-week plan."
    )


REPAIR_SYSTEM = PLANNER_SYSTEM + """

You are now repairing an existing plan that failed an automatic check.
Fix ONLY the listed violations. Keep every other day exactly as it is.
Make sure a fix does not create a new violation (for example lowering one week can break the 10% rule for the next).
Return the full corrected 8-week plan."""


def repair_user(profile: Profile, plan_json: str, violations: list[Violation]) -> str:
    lines = "\n".join(f"- {v.as_line()}" for v in violations)
    return f"{planner_user(profile)}\n\nCurrent plan (JSON):\n{plan_json}\n\nViolations to fix:\n{lines}"
