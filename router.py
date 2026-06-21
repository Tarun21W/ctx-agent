"""Opt-in, quality-based model routing.

Routing is conservative by design: it only acts when the client explicitly
requests the trigger alias (default "auto"). Any concrete model name is passed
straight through, so ctxcut never overrides a model you deliberately chose.

v0 uses cheap, deterministic heuristics (size + complexity keywords). A learned
classifier (RouteLLM-style, or an embedding + logistic head) is the obvious
upgrade and slots in behind the same choose_model() signature.
"""
import re

from .config import Config
from .metering import count_messages

_COMPLEX_HINTS = re.compile(
    r"\b(refactor|architect|design|debug|optimi[sz]e|migrate|implement|"
    r"algorithm|concurren\w*|race condition|security|proof|derive)\b",
    re.IGNORECASE,
)


def _joined_text(messages):
    return " ".join(
        m.get("content", "") for m in messages if isinstance(m.get("content"), str)
    )


def choose_model(messages, requested_model, cfg: Config):
    """Return (model_string, reason)."""
    if requested_model != cfg.route_trigger_model:
        return requested_model, "passthrough"
    if not cfg.routing_enabled:
        return cfg.strong_model, "routing-disabled->strong"

    tokens = count_messages(messages)
    text = _joined_text(messages)
    is_complex = bool(_COMPLEX_HINTS.search(text)) or text.count("```") >= 4

    if tokens >= cfg.strong_token_threshold or is_complex:
        return cfg.strong_model, f"strong(tokens={tokens},complex={is_complex})"
    return cfg.cheap_model, f"cheap(tokens={tokens})"
