"""Token counting (approximate) and cumulative savings metering.

Token counts use tiktoken's cl100k_base encoding as a provider-agnostic
estimate. It is not exact for non-OpenAI models, but it is consistent, which
is what matters for *relative* before/after savings reporting.
"""
import threading
import time

# tiktoken is loaded lazily and may fail (e.g. offline first run, since it
# fetches its BPE file once). We cache the encoder if available and otherwise
# fall back to a ~4-chars-per-token heuristic, so the proxy never hard-fails.
_enc = None
_enc_tried = False


def _encoder():
    global _enc, _enc_tried
    if not _enc_tried:
        _enc_tried = True
        try:
            import tiktoken
            _enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _enc = None
    return _enc


def count_text(text) -> int:
    if not text:
        return 0
    enc = _encoder()
    if enc is not None:
        try:
            return len(enc.encode(str(text)))
        except Exception:
            pass
    return max(1, len(str(text)) // 4)  # heuristic fallback


def count_messages(messages) -> int:
    """Estimate input tokens for a list of chat messages, including tool calls."""
    total = 0
    for m in messages or []:
        total += 4  # rough per-message structural overhead
        content = m.get("content")
        if isinstance(content, str):
            total += count_text(content)
        elif isinstance(content, list):  # multimodal content parts
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    total += count_text(part.get("text", ""))
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function", {}) or {}
            total += count_text(fn.get("name", "")) + count_text(fn.get("arguments", ""))
    return total


class Meter:
    """Process-local, thread-safe running totals. Swap for Redis later."""

    def __init__(self):
        self._lock = threading.Lock()
        self.requests = 0
        self.tokens_original = 0
        self.tokens_optimized = 0
        self.model_counts = {}
        self.started = time.time()

    def record(self, original, optimized, model):
        with self._lock:
            self.requests += 1
            self.tokens_original += original
            self.tokens_optimized += optimized
            self.model_counts[model] = self.model_counts.get(model, 0) + 1

    def snapshot(self):
        with self._lock:
            saved = self.tokens_original - self.tokens_optimized
            pct = (saved / self.tokens_original * 100) if self.tokens_original else 0.0
            return {
                "requests": self.requests,
                "input_tokens_original": self.tokens_original,
                "input_tokens_optimized": self.tokens_optimized,
                "input_tokens_saved": saved,
                "input_reduction_pct": round(pct, 1),
                "model_distribution": dict(self.model_counts),
                "uptime_seconds": round(time.time() - self.started, 1),
            }


METER = Meter()
