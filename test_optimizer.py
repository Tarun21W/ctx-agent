"""Tests for the context optimizer. Run: pytest -q"""
from ctxcut.config import Config
from ctxcut.optimizer import optimize


def _cfg(**over):
    c = Config()
    for k, v in over.items():
        setattr(c, k, v)
    return c


def test_dedup_collapses_repeated_file_block():
    big = "def f():\n    return 1\n" * 40  # > 400 chars, resent twice
    msgs = [
        {"role": "system", "content": "you are a coding agent"},
        {"role": "user", "content": big},
        {"role": "assistant", "content": "ok"},
        {"role": "user", "content": big},  # identical resend
    ]
    out, stats = optimize(msgs, _cfg(history_window_enabled=False, collapse_tool_outputs=False))
    assert "elided" in out[3]["content"]
    assert out[1]["content"] == big  # first copy preserved
    assert stats["saved"] > 0


def test_collapse_old_tool_outputs():
    msgs = [
        {"role": "tool", "content": "X" * 2000},  # old, should truncate
        {"role": "assistant", "content": "thinking"},
        {"role": "tool", "content": "Y" * 2000},  # recent, kept
    ]
    out, _ = optimize(
        msgs,
        _cfg(dedup_enabled=False, history_window_enabled=False,
             tool_recent_keep=1, tool_truncate_chars=500),
    )
    assert "truncated" in out[0]["content"]
    assert out[2]["content"] == "Y" * 2000


def test_history_window_elides_oldest():
    msgs = [{"role": "system", "content": "sys"}]
    msgs += [{"role": "user", "content": "Z" * 4000} for _ in range(10)]
    out, stats = optimize(
        msgs,
        _cfg(dedup_enabled=False, collapse_tool_outputs=False,
             history_token_budget=2000, history_recent_keep=3),
    )
    assert out[0]["role"] == "system"
    assert "elided" in out[1]["content"]
    assert len(out) == 1 + 1 + 3  # system + placeholder + 3 recent
    assert stats["saved"] > 0


def test_input_not_mutated():
    msgs = [{"role": "user", "content": "hello"}]
    optimize(msgs, _cfg())
    assert msgs == [{"role": "user", "content": "hello"}]
