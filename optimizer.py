"""Code-aware context optimization.

These are intentionally *structural*, lossless-ish transforms tuned for the way
coding agents actually waste tokens: the same files and tool outputs resent on
every turn, and ever-growing conversation history.

What this module deliberately does NOT do: LLMLingua-style perplexity token
pruning on the message bodies. That works for prose/RAG but is unsafe on code,
where dropping a "low-information" token (a bracket, an operator, a variable
name) silently corrupts the prompt. We only remove provably redundant content.
"""
import copy

from .config import Config
from .metering import count_messages

DEDUP_PLACEHOLDER = "[ctxcut: identical content elided — see earlier message #{idx}]"
TOOL_TRUNC = "\n…[ctxcut: tool output truncated, {n} chars omitted]"
HISTORY_PLACEHOLDER = "[ctxcut: {n} earlier message(s) elided to fit the context budget]"


def optimize(messages, cfg: Config):
    """Return (optimized_messages, stats). Pure: input is not mutated."""
    before = count_messages(messages)
    msgs = copy.deepcopy(messages)
    transforms = []

    if cfg.dedup_enabled:
        msgs, n = _dedup_blocks(msgs, cfg)
        if n:
            transforms.append(f"dedup={n}")

    if cfg.collapse_tool_outputs:
        msgs, n = _collapse_tool_outputs(msgs, cfg)
        if n:
            transforms.append(f"collapse_tools={n}")

    if cfg.history_window_enabled:
        msgs, n = _history_window(msgs, cfg)
        if n:
            transforms.append(f"history_elided={n}")

    after = count_messages(msgs)
    return msgs, {"before": before, "after": after, "saved": before - after, "transforms": transforms}


def _dedup_blocks(msgs, cfg: Config):
    """Replace exact-duplicate large string messages with a back-reference.

    Conservative on purpose: only exact matches above a size threshold, so we
    never break the first authoritative copy of a file or system prompt.
    """
    seen = {}
    count = 0
    for i, m in enumerate(msgs):
        content = m.get("content")
        if isinstance(content, str) and len(content) >= cfg.dedup_min_chars:
            if content in seen:
                m["content"] = DEDUP_PLACEHOLDER.format(idx=seen[content])
                count += 1
            else:
                seen[content] = i
    return msgs, count


def _collapse_tool_outputs(msgs, cfg: Config):
    """Truncate older tool/function result messages, keeping the most recent N."""
    tool_idxs = [i for i, m in enumerate(msgs) if m.get("role") in ("tool", "function")]
    keep = set(tool_idxs[-cfg.tool_recent_keep:]) if cfg.tool_recent_keep > 0 else set()
    count = 0
    for i in tool_idxs:
        if i in keep:
            continue
        content = msgs[i].get("content")
        if isinstance(content, str) and len(content) > cfg.tool_truncate_chars:
            omitted = len(content) - cfg.tool_truncate_chars
            msgs[i]["content"] = content[: cfg.tool_truncate_chars] + TOOL_TRUNC.format(n=omitted)
            count += 1
    return msgs, count


def _history_window(msgs, cfg: Config):
    """Once over budget, collapse the oldest non-system turns into a placeholder.

    v0 limitation: if elided turns contain tool_calls whose matching tool
    results sit outside the kept window, strict providers may reject the request.
    Keep the budget generous (default 24k) so this rarely triggers, or disable
    via OPTIMIZE_HISTORY_WINDOW=false. Pairing-aware elision is on the roadmap.
    """
    if count_messages(msgs) <= cfg.history_token_budget:
        return msgs, 0

    system = [m for m in msgs if m.get("role") == "system"]
    rest = [m for m in msgs if m.get("role") != "system"]
    if len(rest) <= cfg.history_recent_keep:
        return msgs, 0

    recent = rest[-cfg.history_recent_keep:]
    older = rest[: -cfg.history_recent_keep]
    placeholder = {"role": "user", "content": HISTORY_PLACEHOLDER.format(n=len(older))}
    return system + [placeholder] + recent, len(older)
