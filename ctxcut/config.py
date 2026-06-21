"""Configuration for ctxcut, driven entirely by environment variables.

Everything has a sane default so the proxy runs with zero config except an
upstream API key. See .env.example for the full list.
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv
load_dotenv()


def _bool(value, default=False):
    if value is None:
        return default
    return str(value).lower() in ("1", "true", "yes", "on")


@dataclass
class Config:
    # --- Upstream (where requests are dispatched) -----------------------------
    # Any OpenAI-compatible endpoint: OpenRouter, OpenAI, a LiteLLM proxy, etc.
    upstream_base_url: str = os.getenv("UPSTREAM_BASE_URL", "https://openrouter.ai/api/v1")
    upstream_api_key: str = os.getenv("UPSTREAM_API_KEY", "")

    # --- Routing (opt-in, quality-based) --------------------------------------
    # Routing only kicks in when the client asks for `route_trigger_model`
    # (default "auto"). Any other model name is passed through untouched, so
    # ctxcut never silently changes a model you explicitly requested.
    routing_enabled: bool = _bool(os.getenv("ROUTING_ENABLED"), True)
    route_trigger_model: str = os.getenv("ROUTE_TRIGGER_MODEL", "auto")
    cheap_model: str = os.getenv("ROUTER_CHEAP_MODEL", "anthropic/claude-haiku-4.5")
    strong_model: str = os.getenv("ROUTER_STRONG_MODEL", "anthropic/claude-sonnet-4.6")
    strong_token_threshold: int = int(os.getenv("ROUTE_STRONG_TOKEN_THRESHOLD", "8000"))

    # --- Context optimizer (the differentiator) -------------------------------
    optimize_enabled: bool = _bool(os.getenv("OPTIMIZE_ENABLED"), True)

    # 1) Dedup: drop exact-duplicate large text blocks resent across turns.
    dedup_enabled: bool = _bool(os.getenv("OPTIMIZE_DEDUP"), True)
    dedup_min_chars: int = int(os.getenv("OPTIMIZE_DEDUP_MIN_CHARS", "400"))

    # 2) Collapse stale tool/function outputs beyond the most recent N.
    collapse_tool_outputs: bool = _bool(os.getenv("OPTIMIZE_COLLAPSE_TOOLS"), True)
    tool_recent_keep: int = int(os.getenv("OPTIMIZE_TOOL_RECENT_KEEP", "2"))
    tool_truncate_chars: int = int(os.getenv("OPTIMIZE_TOOL_TRUNCATE_CHARS", "500"))

    # 3) History window: elide the oldest turns once the budget is exceeded.
    history_window_enabled: bool = _bool(os.getenv("OPTIMIZE_HISTORY_WINDOW"), True)
    history_token_budget: int = int(os.getenv("OPTIMIZE_HISTORY_BUDGET", "24000"))
    history_recent_keep: int = int(os.getenv("OPTIMIZE_HISTORY_RECENT_KEEP", "6"))

    # --- Server ---------------------------------------------------------------
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "4000"))


CONFIG = Config()
