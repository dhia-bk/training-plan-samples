"""Pipeline settings. Model and keys come from .env, everything else is a constant here."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def env_first(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


ANTHROPIC_API_KEY = env_first("ANTHROPIC_API_KEY")
OPENAI_API_KEY = env_first("OPENAI_API_KEY")
OPENROUTER_API_KEY = env_first("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = env_first("MODEL")

TEMPERATURE = 0.2
MAX_OUTPUT_TOKENS = 8192
TIMEOUT_S = 120
LLM_RETRIES = 1  # one retry on transport errors / timeouts

MAX_PLAN_ATTEMPTS = 2  # planner re-runs only when its output is unusable (bad JSON, schema, truncation)
MAX_REPAIR_ROUNDS = 3

PROFILES_PATH = ROOT / "profiles.json"
DOCS_DIR = ROOT / "docs"
RUN_LOG = ROOT / "logs" / "run_log.jsonl"
