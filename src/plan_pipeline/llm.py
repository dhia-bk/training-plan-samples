"""Chat model factory and a structured-output call that returns explicit errors instead of raising."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel

from src.plan_pipeline import config

T = TypeVar("T", bound=BaseModel)


@lru_cache(maxsize=1)
def chat_model() -> Any:
    """Anthropic, else OpenAI, else OpenRouter (OpenAI-compatible). Low temperature, timeout, one retry."""
    if config.ANTHROPIC_API_KEY:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=config.MODEL or "claude-haiku-5-5",
            temperature=config.TEMPERATURE,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            timeout=config.TIMEOUT_S,
            max_retries=config.LLM_RETRIES,
        )
    if config.OPENAI_API_KEY:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=config.MODEL or "gpt-4.1-mini",
            temperature=config.TEMPERATURE,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            timeout=config.TIMEOUT_S,
            max_retries=config.LLM_RETRIES,
        )
    if config.OPENROUTER_API_KEY:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=config.MODEL or "~openai/gpt-luna-latest",
            base_url=config.OPENROUTER_BASE_URL,
            api_key=config.OPENROUTER_API_KEY,
            temperature=config.TEMPERATURE,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            timeout=config.TIMEOUT_S,
            max_retries=config.LLM_RETRIES,
        )
    raise RuntimeError("No ANTHROPIC_API_KEY, OPENAI_API_KEY or OPENROUTER_API_KEY set")


def model_name() -> str:
    model = chat_model()
    return getattr(model, "model", None) or getattr(model, "model_name", "unknown")


@dataclass
class StructuredResult(Generic[T]):
    value: Optional[T] = None
    error_kind: Optional[str] = None  # llm_call_failed | truncated | schema_error
    error: Optional[str] = None
    stop_reason: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.value is not None


def call_structured(schema: type[T], system: str, user: str) -> StructuredResult[T]:
    """Ask the model for `schema`. Never raises: failures come back as error_kind + error."""
    try:
        runnable = chat_model().with_structured_output(schema, include_raw=True)
        out = runnable.invoke([("system", system), ("user", user)])
    except Exception as exc:  # transport, timeout after retry, auth
        return StructuredResult(error_kind="llm_call_failed", error=f"{type(exc).__name__}: {exc}"[:500])

    raw = out.get("raw")
    meta = getattr(raw, "response_metadata", {}) or {}
    stop = meta.get("stop_reason") or meta.get("finish_reason")
    parsed = out.get("parsed")
    if parsed is not None and out.get("parsing_error") is None:
        value = parsed if isinstance(parsed, schema) else schema.model_validate(parsed)
        return StructuredResult(value=value, stop_reason=stop)

    kind = "truncated" if stop in ("max_tokens", "length") else "schema_error"
    return StructuredResult(error_kind=kind, error=str(out.get("parsing_error"))[:800], stop_reason=stop)
