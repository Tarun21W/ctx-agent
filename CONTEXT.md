# ctxcut — Application Context

> A code-aware, OpenAI-compatible proxy that reduces input-token spend for coding agents through structural context optimization and opt-in, quality-based model routing.

This document is the single source of truth for what ctxcut is, why it exists, how it is built, and where its boundaries are. It is written for contributors, integrators, and AI agents that need grounding context before working on the codebase. For install-and-run instructions see `README.md`.

---

## 1. What ctxcut is

ctxcut is a small local HTTP service that speaks the **OpenAI Chat Completions API**. You point any IDE, agent, or tool that accepts a custom base URL at it (e.g. `http://localhost:4000/v1`), and it sits transparently between that client and your real LLM provider.

For every request it:

1. **Optimizes the prompt** on the request side — removing provably redundant content that coding agents resend turn after turn.
2. **Optionally routes** the request to a cheaper or stronger model based on difficulty, but only when the client explicitly opts in.
3. **Dispatches** to any OpenAI-compatible upstream (OpenRouter, OpenAI, or a LiteLLM proxy).
4. **Meters** how many input tokens were saved and which model handled the request.

It is intentionally narrow. It does one job — cut wasted input tokens for agentic coding traffic — and leans on mature tools for everything else.

---

## 2. The problem

Coding agents (Cursor, Cline, Aider, Continue, Zed, Claude Code, and similar) are unusually token-hungry for reasons that are structural, not incidental:

- **Repeated file context.** The same files and system prompt are re-sent on nearly every turn of a session.
- **Accumulating tool output.** Each shell command, file read, or search result stays in the transcript and is re-sent on every subsequent call.
- **Unbounded history.** Long agent loops grow the conversation until most of the context window is stale.

This waste is repetitive and predictable, which makes it a good target for deterministic cleanup. The catch: most generic prompt-compression techniques are unsafe on code (see §6.2).

---

## 3. Landscape and positioning

ctxcut deliberately does **not** reinvent the pieces that already exist as mature open source:

| Concern | Owned by | ctxcut's stance |
| :--- | :--- | :--- |
| Universal proxy + multi-provider routing | **LiteLLM** | Use it as a swappable upstream; don't rebuild provider support |
| Perplexity-based prompt compression | **LLMLingua** family (Microsoft) | Deliberately not applied to code; possible future use scoped to prose only |
| Difficulty-based routing | **RouteLLM** and similar | Heuristic v0 today; a learned classifier slots in behind the same interface |
| Compress-then-route as a product | **TokenMix** (commercial) | The combination exists; ctxcut's edge is the coding-agent-specific structural cleanup and zero-config DX |

**The honest framing:** raw token savings is a depreciating prize. Model prices keep falling and providers now cache repeated prefixes natively. The durable value here is (a) the agentic-coding-specific structural cleanup that generic tools don't do, and (b) latency/quality routing. ctxcut is positioned there, not as a generic "save money" wrapper.

---

## 4. Design principles

1. **Conservative by default.** Only remove content that is provably redundant. Never silently change a model the user explicitly named.
2. **Code-safe.** No transform may corrupt code semantics. This rules out token-level pruning inside message bodies.
3. **Compose, don't reinvent.** Dispatch is delegated to any OpenAI-compatible upstream so 100+ providers come for free via LiteLLM.
4. **Transparent.** Every request reports what it did via response headers and a running `/stats` endpoint.
5. **Zero-config to start.** Runs with only an upstream API key; every behavior is individually toggleable via environment variables.
6. **Fault-tolerant.** Optional dependencies (e.g. tiktoken's downloadable encoding) degrade gracefully rather than hard-failing.

---

## 5. Architecture

```mermaid
flowchart LR
    A["IDE / coding agent<br/>(OpenAI Chat API)"] --> B
    subgraph ctxcut
      B["Optimize<br/>dedup · tool collapse · history window"] --> C["Route<br/>auto → cheap | strong"]
      C --> D["Meter<br/>before/after savings"]
    end
    D --> E["Forward (stream or JSON)"]
    E --> F["OpenAI-compatible upstream<br/>OpenRouter · OpenAI · LiteLLM proxy"]
```

All optimization happens on the **request** side, because that is where input-token savings live. Responses are passed through untouched, which is why streaming works transparently.

---

## 6. Components

The package lives under `src/ctxcut/`. Each module has a single responsibility.

### 6.1 Proxy / API surface — `main.py`

A FastAPI app exposing four routes (full reference in §8). The core handler `POST /v1/chat/completions`:

1. Reads the request body, messages, requested model, and `stream` flag.
2. Runs the optimizer (if enabled) over `messages`.
3. Asks the router to choose a model.
4. Rewrites `body["messages"]` and `body["model"]`.
5. Records the result in the meter and logs a one-line summary.
6. Forwards to the upstream — buffered JSON for non-streaming, byte-stream passthrough for streaming.
7. Attaches `X-ctxcut-*` debug headers to the response.

### 6.2 Context optimizer — `optimizer.py`

The differentiator. Pure function: input messages are never mutated (a deep copy is transformed and returned alongside stats). Three independently toggleable transforms run in order:

1. **Dedup (`_dedup_blocks`).** Exact-duplicate string messages above `dedup_min_chars` (default 400) are replaced — after their first occurrence — with a back-reference placeholder. This catches files and system prompts resent every turn. Conservative: exact match only, first copy always preserved.
2. **Collapse stale tool outputs (`_collapse_tool_outputs`).** Messages with role `tool`/`function`, except the most recent `tool_recent_keep` (default 2), are truncated to `tool_truncate_chars` (default 500) with an omission marker.
3. **History window (`_history_window`).** Once total estimated tokens exceed `history_token_budget` (default 24000), the oldest non-system turns are collapsed into a single placeholder, preserving all system messages plus the last `history_recent_keep` (default 6) turns.

**What it deliberately does NOT do:** LLMLingua-style perplexity token pruning on message bodies. That technique drops "low-information" tokens, which is fine for prose and RAG but silently corrupts code — a dropped bracket, operator, or renamed variable breaks the prompt. ctxcut only removes content that is provably redundant.

### 6.3 Router — `router.py`

Opt-in and conservative. `choose_model(messages, requested_model, cfg)` returns `(model, reason)`:

- If the requested model is **not** the trigger alias (`route_trigger_model`, default `"auto"`), it is passed through unchanged. ctxcut never overrides an explicit model choice.
- If routing is disabled, `"auto"` falls back to the strong model.
- Otherwise it estimates tokens and detects complexity (regex keyword hints like *refactor / architect / debug / optimize / security*, or ≥ 4 code fences). It returns the **strong** model when tokens ≥ `strong_token_threshold` (default 8000) or the request looks complex, else the **cheap** model.

The heuristics are intentionally cheap and deterministic for v0. A learned classifier (RouteLLM-style, or an embedding + logistic head) is the planned upgrade and fits behind the identical signature.

### 6.4 Metering — `metering.py`

- `count_text` / `count_messages` estimate input tokens using tiktoken's `cl100k_base` encoding. tiktoken is loaded lazily and, if its encoding file can't be fetched (e.g. offline first run), falls back to a ~4-chars-per-token heuristic so the proxy never hard-fails.
- Counts are provider-agnostic estimates. They are not exact for non-OpenAI models, but they are *consistent*, which is what matters for relative before/after reporting.
- `Meter` is a thread-safe, process-local accumulator (requests, original vs optimized tokens, per-model counts). `snapshot()` returns totals plus a reduction percentage. This is the obvious place to swap in Redis for multi-instance deployments.

### 6.5 Provider dispatch

Dispatch is a thin `httpx` forward to `UPSTREAM_BASE_URL` + `/chat/completions` with a bearer token and OpenRouter attribution headers (ignored by other providers). Because the upstream is any OpenAI-compatible endpoint, pointing it at a **LiteLLM proxy** inherits 100+ providers with no extra code in ctxcut.

### 6.6 Configuration — `config.py`

A single dataclass populated entirely from environment variables with safe defaults. See §7 for the full reference.

### 6.7 CLI — `cli.py`

Installs a `ctxcut` console script that launches uvicorn against `ctxcut.main:app` on the configured host/port.

---

## 7. Configuration reference

All via environment variables (see `.env.example`).

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `UPSTREAM_BASE_URL` | `https://openrouter.ai/api/v1` | Any OpenAI-compatible endpoint (OpenRouter / OpenAI / LiteLLM) |
| `UPSTREAM_API_KEY` | _(empty)_ | Bearer token for the upstream |
| `ROUTING_ENABLED` | `true` | Master switch for routing |
| `ROUTE_TRIGGER_MODEL` | `auto` | Model alias that opts a request into routing |
| `ROUTER_CHEAP_MODEL` | `anthropic/claude-haiku-4.5` | Target for easy requests |
| `ROUTER_STRONG_MODEL` | `anthropic/claude-sonnet-4.6` | Target for hard/long requests |
| `ROUTE_STRONG_TOKEN_THRESHOLD` | `8000` | Token count above which "strong" is chosen |
| `OPTIMIZE_ENABLED` | `true` | Master switch for the optimizer |
| `OPTIMIZE_DEDUP` | `true` | Enable exact-duplicate block dedup |
| `OPTIMIZE_DEDUP_MIN_CHARS` | `400` | Minimum block size to dedup |
| `OPTIMIZE_COLLAPSE_TOOLS` | `true` | Enable stale tool-output collapse |
| `OPTIMIZE_TOOL_RECENT_KEEP` | `2` | Recent tool outputs kept intact |
| `OPTIMIZE_TOOL_TRUNCATE_CHARS` | `500` | Truncation length for older tool outputs |
| `OPTIMIZE_HISTORY_WINDOW` | `true` | Enable history windowing |
| `OPTIMIZE_HISTORY_BUDGET` | `24000` | Token budget before oldest turns are elided |
| `OPTIMIZE_HISTORY_RECENT_KEEP` | `6` | Recent non-system turns always kept |
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `4000` | Bind port |

> Verify the default model strings against your provider; OpenRouter naming changes over time.

---

## 8. API reference

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness check → `{"ok": true}` |
| `GET` | `/stats` | Running savings snapshot (requests, original/optimized tokens, saved, reduction %, model distribution, uptime) |
| `GET` | `/v1/models` | Advertises the routing alias so probing clients see it |
| `POST` | `/v1/chat/completions` | Main proxy endpoint; OpenAI-compatible request and response |

**Response debug headers** on `/v1/chat/completions`:

- `X-ctxcut-model` — the model actually dispatched to
- `X-ctxcut-route` — routing reason (e.g. `passthrough`, `cheap(...)`, `strong(...)`)
- `X-ctxcut-tokens-original` / `X-ctxcut-tokens-optimized` / `X-ctxcut-tokens-saved`

---

## 9. Request lifecycle

1. Client sends an OpenAI-format chat request to `http://localhost:4000/v1/chat/completions`. Using `model: "auto"` opts into routing; any concrete model name is passed through.
2. ctxcut counts original input tokens.
3. Optimizer runs (dedup → tool collapse → history window), producing optimized messages and stats.
4. Router selects the dispatch model.
5. Meter records original vs optimized tokens and the chosen model; a log line is emitted.
6. Request is forwarded to the upstream; response is returned (streamed or buffered) with `X-ctxcut-*` headers.

---

## 10. Integration

Set the client's **API Base URL** to `http://localhost:4000/v1` and use `auto` as the model to enable routing. Works with any tool that accepts a custom OpenAI base URL (Cursor, Cline, Continue, Aider, Zed, and others). Because the request/response shapes are standard OpenAI, no client-side changes beyond the base URL are required.

---

## 11. Known limitations and risks

- **History windowing vs tool-call pairing.** Aggressive elision can orphan a `tool_calls` message from its matching `tool` result, which strict providers reject. The default budget (24000) is high enough that this rarely fires; disable with `OPTIMIZE_HISTORY_WINDOW=false` or keep the budget generous. **Pairing-aware compaction is the first real correctness item on the roadmap.**
- **Dedup is exact-match only.** Near-duplicate file blocks (e.g. a file with one changed line) are not yet detected.
- **Routing is heuristic.** Keyword/size rules misclassify some requests; treat the cheap/strong split as a coarse first pass.
- **Token counts are estimates.** tiktoken `cl100k_base` is not exact for non-OpenAI models; figures are directionally correct, not billing-accurate.
- **Streaming is pure passthrough.** Correct and intended (savings are request-side), but should be smoke-tested against a live key with `stream: true` from the actual IDE before any release.

---

## 12. Roadmap

- Anthropic `/v1/messages` adapter (for Claude Code and similar native clients)
- Pairing-aware history compaction; semantic dedup of near-identical file blocks
- Exact + semantic response cache
- Learned router (RouteLLM-style classifier) behind the existing interface
- Optional LLMLingua pass scoped strictly to prose-only message segments, never code
- Savings dashboard
- Benchmark harness: replay real agent session traces and publish before/after token, cost, and task-success numbers

---

## 13. Repository layout

```
ctxcut/
├── README.md
├── CONTEXT.md            # this document
├── pyproject.toml        # deps + console script (ctxcut)
├── .env.example
├── .gitignore
├── src/ctxcut/
│   ├── __init__.py
│   ├── config.py         # env-driven settings
│   ├── metering.py       # token counting + savings meter
│   ├── optimizer.py      # code-aware context optimization
│   ├── router.py         # opt-in quality-based routing
│   ├── providers.py      # (reserved) upstream dispatch helpers
│   ├── main.py           # FastAPI app + routes
│   └── cli.py            # `ctxcut` entry point
└── tests/
    └── test_optimizer.py
```

---

## 14. Testing

`pytest -q` covers the optimizer: duplicate-block dedup, stale tool-output collapse, oldest-history elision, and the guarantee that input messages are never mutated. The optimizer's purity makes it the cheapest and highest-value surface to test; routing and metering are thin enough to validate by inspection plus a live smoke test.

---

## 15. Tech stack

Python 3.10+ · FastAPI · uvicorn · httpx · tiktoken. No heavy agent framework; the dispatch path is deliberately thin.

---

## 16. License

MIT.
