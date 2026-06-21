# ctxcut

A small, open-source proxy that sits between your coding agent and your LLM provider and cuts what you spend on **input tokens** — without changing your IDE or your code.

> `ctxcut` is a placeholder name — rename freely before you publish.

It does three things, all on the request side, all tuned for how coding agents actually waste tokens:

1. **Dedup** — the same file/system block resent on every turn is collapsed to a back-reference after its first appearance.
2. **Collapse stale tool outputs** — old tool/function results are truncated; the most recent ones are kept intact.
3. **History windowing** — once the conversation exceeds a token budget, the oldest turns are elided into a placeholder.

Plus **opt-in, quality-based routing**: ask for `model: "auto"` and easy requests go to a cheap/fast model while long or complex ones go to a strong model. Any concrete model name passes through untouched.

## Why this exists (and what it deliberately is *not*)

The universal-proxy and provider-routing problem is already solved by **LiteLLM**, and prompt compression is owned by Microsoft's **LLMLingua** family. `ctxcut` does not reinvent either. Instead:

- It speaks the OpenAI Chat Completions API, so it works with any IDE/tool that lets you set a base URL (Cursor, Cline, Continue, Aider, Zed, etc.).
- The upstream is *any* OpenAI-compatible endpoint — including a **LiteLLM proxy**, so you inherit 100+ providers instead of rebuilding them.
- It **does not run LLMLingua-style perplexity token-pruning on your code.** That technique drops "low-information" tokens, which is fine for prose/RAG but silently corrupts code (a dropped bracket or renamed variable breaks the prompt). `ctxcut` only removes *provably redundant* content.

The honest framing: raw token savings is a shrinking prize as model prices fall and providers add native prefix caching. The durable value here is (a) the agentic-coding-specific structural cleanup and (b) routing for cost/latency. Position it there.

## Quickstart

```bash
git clone <your-repo> && cd ctxcut
cp .env.example .env          # set UPSTREAM_API_KEY (OpenRouter key by default)
pip install -e .
ctxcut                        # serves http://localhost:4000/v1
```

Point any tool at it. Example with the OpenAI Python client:

```python
from openai import OpenAI
client = OpenAI(base_url="http://localhost:4000/v1", api_key="anything")

client.chat.completions.create(
    model="auto",  # "auto" => ctxcut routes; a real model name => passthrough
    messages=[{"role": "user", "content": "Refactor this module ..."}],
)
```

In an IDE, set the **API Base URL** to `http://localhost:4000/v1` and use `auto` as the model to enable routing.

Every response carries debug headers: `X-ctxcut-tokens-saved`, `X-ctxcut-model`, `X-ctxcut-route`. Live totals are at `GET /stats`.

## Configuration

All via env vars (see `.env.example`). Highlights: `UPSTREAM_BASE_URL` / `UPSTREAM_API_KEY`, the router model pool and `ROUTE_STRONG_TOKEN_THRESHOLD`, and per-transform toggles like `OPTIMIZE_DEDUP`, `OPTIMIZE_COLLAPSE_TOOLS`, `OPTIMIZE_HISTORY_WINDOW`. Verify the default model strings against your provider — OpenRouter naming changes.

## Architecture

```
IDE / coding agent
      │  OpenAI Chat Completions API
      ▼
┌──────────── ctxcut ────────────┐
│ optimize (dedup · tools · win) │   ← request-side token reduction
│ route   (auto → cheap|strong)  │   ← opt-in, heuristic v0
│ meter   (before/after savings) │
└────────────────┬───────────────┘
                 ▼  forward (stream or JSON)
   any OpenAI-compatible upstream
   (OpenRouter · OpenAI · LiteLLM proxy)
```

Token counts use tiktoken when available and fall back to a heuristic offline.

## Known v0 limitations

- **History windowing and tool-call pairing.** Aggressive elision can orphan a `tool_calls`/`tool` result pair and trip strict providers. The budget defaults high (24k) so it rarely fires; pairing-aware elision is on the roadmap. Disable with `OPTIMIZE_HISTORY_WINDOW=false`.
- Dedup is exact-match only (no near-duplicate detection yet).
- Routing is heuristic, not learned.

## Roadmap

- Anthropic `/v1/messages` adapter (for Claude Code and similar)
- Pairing-aware history compaction; semantic dedup of near-identical file blocks
- Exact + semantic response cache
- Learned router (RouteLLM-style classifier) behind the same interface
- Optional LLMLingua pass scoped to **prose-only** message segments, never code
- Savings dashboard

## License

MIT.
