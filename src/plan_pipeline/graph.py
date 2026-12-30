"""LangGraph wiring: plan -> check -> (repair -> check)* -> publish."""
from __future__ import annotations

from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from src.plan_pipeline import config
from src.plan_pipeline.llm import call_structured, model_name
from src.plan_pipeline.models import Plan, Profile, Violation
from src.plan_pipeline.prompt import PLANNER_SYSTEM, planner_user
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
              weekly_km=_weekly_km(result.value), outcome="ok")
    return {"plan_attempts": attempt, "plan": result.value, "error": None}


def _weekly_km(plan: Plan) -> list[float]:
    return [round(sum(d.distance_km for d in w.days), 1) for w in plan.weeks]


# ---------- routing ----------

def route_after_plan(state: PipelineState) -> str:
    if state.get("plan") is not None:
        return "done"
    return "plan" if state["plan_attempts"] < config.MAX_PLAN_ATTEMPTS else "done"


# ---------- graph ----------

def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("plan", plan_node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", route_after_plan, {"plan": "plan", "done": END})
    return graph.compile()
