"""Entry point: python run.py [profile_id ...]"""
from __future__ import annotations

import json
import logging
import sys

from src.plan_pipeline.config import PROFILES_PATH
from src.plan_pipeline.graph import build_graph
from src.plan_pipeline.models import Profile


def load_profiles(only: list[str]) -> list[Profile]:
    profiles = [Profile.model_validate(p) for p in json.loads(PROFILES_PATH.read_text())]
    return [p for p in profiles if not only or p.id in only]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = build_graph()
    for profile in load_profiles(sys.argv[1:]):
        final = app.invoke({"profile": profile})
        print(profile.id, "plan" if final.get("plan") else f"no plan: {final.get('error')}")


if __name__ == "__main__":
    main()
