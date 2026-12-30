"""LangGraph wiring: plan -> check -> (repair -> check)* -> publish."""
from __future__ import annotations

from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from src.plan_pipeline import config
from src.plan_pipeline.checks import run_checks, weekly_km
from src.plan_pipeline.llm import call_structured, model_name
from src.plan_pipeline.models import Plan, Profile, Violation
from src.plan_pipeline.prompt import PLANNER_SYSTEM, REPAIR_SYSTEM, planner_user, repair_user
from src.plan_pipeline.publish import write_plan_page, write_status
from src.plan_pipeline.run_log import log_event


class PipelineState(TypedDict, total=False):
    profile: Profile
    plan: Optional[Plan]
    violations: list[Violation]
    plan_attempts: int
    repair_rounds: int
    error: Optional[str]
    outcome: str  # passed | rejected
    reason: str


# ---------- nodes ----------

def plan_node(state: PipelineState) -> PipelineState:
    profile = state["profile"]
    attempt = state.get("plan_attempts", 0) + 1
    result = call_structured(Plan, PLANNER_SYSTEM, planner_user(profile))
    if not result.ok:
        log_event("plan.failed", profile=profile.id, step="plan", attempt=attempt, model=model_name(),
                  error_kind=result.error_kind, error=result.error, stop_reason=result.stop_reason, outcome="error")
        return {"plan_attempts": attempt, "plan": None, "error": f"{result.error_kind}: {result.error}"}
    log_event("plan.created", profile=profile.id, step="plan", attempt=attempt, model=model_name(),
              weekly_km=weekly_km(result.value), outcome="ok")
    return {"plan_attempts": attempt, "plan": result.value, "error": None}


def check_node(state: PipelineState) -> PipelineState:
    profile, plan = state["profile"], state["plan"]
    violations = run_checks(plan, profile)
    log_event("check.done", profile=profile.id, step="check", attempt=state.get("repair_rounds", 0),
              violations=[v.model_dump() for v in violations], weekly_km=weekly_km(plan),
              outcome="pass" if not violations else "fail")
    return {"violations": violations}


def repair_node(state: PipelineState) -> PipelineState:
    profile, plan, violations = state["profile"], state["plan"], state["violations"]
    attempt = state.get("repair_rounds", 0) + 1
    result = call_structured(Plan, REPAIR_SYSTEM, repair_user(profile, plan.model_dump_json(), violations))
    if not result.ok:
        log_event("repair.failed", profile=profile.id, step="repair", attempt=attempt,
                  violations=[v.as_line() for v in violations], error_kind=result.error_kind,
                  error=result.error, stop_reason=result.stop_reason, outcome="error")
        return {"repair_rounds": attempt}  # keep the previous plan; the round still counts
    changes = diff_plans(plan, result.value)
    log_event("repair.applied", profile=profile.id, step="repair", attempt=attempt,
              violations=[v.as_line() for v in violations], changes=changes,
              outcome="changed" if changes else "unchanged")
    return {"repair_rounds": attempt, "plan": result.value}


def publish_node(state: PipelineState) -> PipelineState:
    profile, repairs = state["profile"], state.get("repair_rounds", 0)
    plan, violations = state.get("plan"), state.get("violations") or []
    if plan is None:
        outcome, reason, page = "rejected", f"planner produced no valid plan ({state.get('error')})"[:300], None
    elif violations:
        outcome = "rejected"
        reason = f"{len(violations)} violations left after {repairs} repairs: " + "; ".join(
            v.as_line() for v in violations[:3])
        page = None
    else:
        outcome, reason = "passed", f"passed after {repairs} repairs"
        page = write_plan_page(profile, plan, repairs, model_name())
    write_status(profile, outcome=outcome, reason=reason, repairs=repairs, page=page)
    log_event("publish.done", profile=profile.id, step="publish", attempt=repairs, outcome=outcome,
              reason=reason, page=page)
    return {"outcome": outcome, "reason": reason}


def diff_plans(old: Plan, new: Plan) -> list[str]:
    """Human-readable list of day-level changes the repair made."""
    changes = []
    for ow, nw in zip(old.weeks, new.weeks):
        if ow.lighter_week != nw.lighter_week:
            changes.append(f"W{ow.week} lighter_week {ow.lighter_week}->{nw.lighter_week}")
        for od, nd in zip(ow.days, nw.days):
            fields = [f"{k} {getattr(od, k)}->{getattr(nd, k)}"
                      for k in ("type", "distance_km", "duration_min", "intensity") if getattr(od, k) != getattr(nd, k)]
            if fields:
                changes.append(f"W{ow.week}D{od.day} " + ", ".join(fields))
    return changes


# ---------- routing ----------

def route_after_plan(state: PipelineState) -> str:
    if state.get("plan") is not None:
        return "check"
    return "plan" if state["plan_attempts"] < config.MAX_PLAN_ATTEMPTS else "publish"


def route_after_check(state: PipelineState) -> str:
    if not state["violations"]:
        return "publish"
    return "repair" if state.get("repair_rounds", 0) < config.MAX_REPAIR_ROUNDS else "publish"


# ---------- graph ----------

def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("plan", plan_node)
    graph.add_node("check", check_node)
    graph.add_node("repair", repair_node)
    graph.add_node("publish", publish_node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", route_after_plan, {"plan": "plan", "check": "check", "publish": "publish"})
    graph.add_conditional_edges("check", route_after_check, {"repair": "repair", "publish": "publish"})
    graph.add_edge("repair", "check")
    graph.add_edge("publish", END)
    return graph.compile()
