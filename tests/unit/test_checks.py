from src.plan_pipeline.checks import run_checks
from src.plan_pipeline.models import Day, Plan, Profile, Week

PROFILE = Profile(id="t", name="t", goal="10k", race_distance_km=10, days_per_week=3,
                  current_weekly_km=20, age=30)


def _day(n, type_="rest", km=0.0, minutes=0, intensity="rest"):
    return Day(day=n, type=type_, distance_km=km, duration_min=minutes, intensity=intensity, description="x")


def _week(n, km_easy=6.5, km_long=6.0, race=False):
    days = [_day(i) for i in range(1, 8)]
    days[0] = _day(1, "easy", km_easy, int(km_easy * 6), "easy")
    days[2] = _day(3, "tempo", 5, 25, "moderate") if not race else _day(3, "easy", 4, 24, "easy")
    days[5] = _day(6, "long", km_long, int(km_long * 6.5), "easy") if not race else _day(6, "rest")
    if race:
        days[6] = _day(7, "race", 10, 45, "hard")
    return Week(week=n, days=days)


def good_plan() -> Plan:
    return Plan(weeks=[_week(i) for i in range(1, 8)] + [_week(8, km_easy=3, race=True)])


def rules(plan):
    return {v.rule for v in run_checks(plan, PROFILE)}


def test_good_plan_passes():
    assert run_checks(good_plan(), PROFILE) == []


def test_growth_over_10_percent_flagged():
    plan = good_plan()
    plan.weeks[3].days[0].distance_km = 12
    plan.weeks[3].days[0].duration_min = 72
    assert "weekly_growth" in rules(plan)


def test_lighter_week_then_rebound_allowed():
    plan = good_plan()
    plan.weeks[3].lighter_week = True
    plan.weeks[3].days[0].distance_km = 2
    plan.weeks[3].days[0].duration_min = 12
    assert "weekly_growth" not in rules(plan)


def test_fast_easy_run_and_back_to_back_hard():
    plan = good_plan()
    plan.weeks[0].days[0].duration_min = 20  # 6 km in 20 min = 3:20/km
    plan.weeks[1].days[0].intensity = "hard"
    plan.weeks[0].days[6] = _day(7, "intervals", 0, 0, "hard")
    got = rules(plan)
    assert {"easy_pace", "back_to_back_hard"} <= got


def test_missing_race_flagged():
    plan = good_plan()
    plan.weeks[7].days[6] = _day(7)
    assert "race_day" in rules(plan)
