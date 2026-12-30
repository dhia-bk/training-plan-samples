"""Entry point: python run.py [profile_id ...]"""
from __future__ import annotations

import json
import logging
import sys

from src.plan_pipeline.config import PROFILES_PATH
from src.plan_pipeline.graph import build_graph
from src.plan_pipeline.models import Profile
from src.plan_pipeline.publish import write_index
from src.plan_pipeline.run_log import log_event


def load_profiles(only: list[str]) -> list[Profile]:
    profiles = [Profile.model_validate(p) for p in json.loads(PROFILES_PATH.read_text())]
    return [p for p in profiles if not only or p.id in only]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("httpx", "anthropic", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    app = build_graph()
    for profile in load_profiles(sys.argv[1:]):
        try:
            final = app.invoke({"profile": profile}, {"recursion_limit": 25})
            print(f"{profile.id}: {final['outcome']} - {final['reason']}")
        except Exception as exc:  # a bug in our code: log it, keep going with the next profile
            log_event("pipeline.crashed", level=logging.ERROR, profile=profile.id, step="pipeline",
                      error=f"{type(exc).__name__}: {exc}"[:500], outcome="crashed")
            print(f"{profile.id}: crashed - {exc}")
    write_index()


if __name__ == "__main__":
    main()
