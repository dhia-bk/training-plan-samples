"""Repair drill: exercise the real repair agent on a known-bad plan.

All three profiles passed the checker on the first try, so the repair loop never
ran against the real model. This drill gets a real plan from the planner, injects
three labelled faults, then runs check -> repair -> check with the real LLM.
Every log line carries drill=true and injected faults are listed. Nothing is published.
"""
from __future__ import annotations

import json
import logging
import sys

from src.plan_pipeline import config
from src.plan_pipeline.graph import check_node, plan_node, repair_node
from src.plan_pipeline.models import Profile
from src.plan_pipeline.run_log import log_event


def inject_faults(plan):
    w3, w8 = plan.weeks[2], plan.weeks[7]
    runs = [d for d in w3.days if d.type not in ("rest", "race")]
    easy = next(d for d in runs if d.type == "easy")
    easy.duration_min = int(easy.distance_km * 3.5)  # easy pace 3:30/km
    longest = max(runs, key=lambda d: d.distance_km)
    longest.distance_km = round(longest.distance_km * 2.2, 1)  # long-run share + growth
    w8.days[-1].distance_km = 15.0  # wrong race distance
    return ["W3 easy run at 3:30/km", "W3 long run x2.2", "W8 race distance 15 km"]


def main(profile_id: str) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    profiles = {p["id"]: Profile.model_validate(p) for p in json.loads(config.PROFILES_PATH.read_text())}
    state = {"profile": profiles[profile_id]}
    state.update(plan_node(state))
    if state.get("plan") is None:
        print("planner failed:", state.get("error"))
        return
    faults = inject_faults(state["plan"])
    log_event("drill.faults_injected", profile=profile_id, step="drill", faults=faults, drill=True)
    state.update(check_node(state))
    while state["violations"] and state.get("repair_rounds", 0) < config.MAX_REPAIR_ROUNDS:
        state.update(repair_node(state))
        state.update(check_node(state))
    outcome = "passed" if not state["violations"] else "rejected"
    log_event("drill.done", profile=profile_id, step="drill", drill=True, outcome=outcome,
              repairs=state.get("repair_rounds", 0), violations_left=[v.as_line() for v in state["violations"]])
    print(f"drill {profile_id}: {outcome} after {state.get('repair_rounds', 0)} repairs")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sub45-10k")
