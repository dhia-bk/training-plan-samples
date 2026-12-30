"""Append-only JSONL run log: one line per pipeline event."""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from typing import Any

from src.plan_pipeline.config import RUN_LOG

logger = logging.getLogger("plan_pipeline")


def log_event(event: str, *, level: int = logging.INFO, **fields: Any) -> None:
    """Write a structured event to logs/run_log.jsonl and echo it to the console."""
    record = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    with RUN_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")
    short = {k: v for k, v in fields.items() if k in ("profile", "step", "attempt", "outcome", "error_kind")}
    logger.log(level, "%s %s", event, short)


def _main() -> None:
    """Record an engineering error after it is fixed: python -m src.plan_pipeline.run_log ..."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--error", required=True)
    parser.add_argument("--fix", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--profile", default=None)
    args = parser.parse_args()
    log_event("engineering.error_fixed", step="engineering", profile=args.profile,
              error=args.error, fix=args.fix, commit=args.commit, outcome="fixed")


if __name__ == "__main__":
    _main()
