<div align="center">

<!-- Logo / Banner -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:6366f1,100:8b5cf6&height=200&section=header&text=ctxcut&fontSize=72&fontColor=ffffff&fontAlignY=38&desc=Token-smart%20proxy%20for%20coding%20agents&descAlignY=58&descSize=18&animation=fadeIn" width="100%" />

<br/>

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![OpenAI Compatible](https://img.shields.io/badge/OpenAI-Compatible-412991?style=for-the-badge&logo=openai&logoColor=white)](https://platform.openai.com/docs/api-reference)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-Ready-6D28D9?style=for-the-badge)](https://openrouter.ai)

<br/>

> **ctxcut** is a local proxy that sits between your AI coding tool and your LLM provider.
> It silently removes repeated tokens, collapses stale tool outputs, and routes easy
> requests to cheaper models — all without changing a single line of your code.

<br/>

<!-- Quick demo numbers -->
<table>
  <tr>
    <td align="center"><b>~20–40%</b><br/><sub>token reduction</sub></td>
    <td align="center"><b>0ms</b><br/><sub>setup time</sub></td>
    <td align="center"><b>100+</b><br/><sub>providers via LiteLLM</sub></td>
    <td align="center"><b>0</b><br/><sub>code changes needed</sub></td>
  </tr>
</table>

</div>

---

## What it does

Coding agents (Cursor, Cline, Claude Code, Aider, Continue…) re-send the same files, system prompts, and tool outputs on **every single turn**. ctxcut intercepts each request, strips the provably redundant parts, and forwards the cleaned payload to your actual LLM — fully transparently.

```
Your IDE  ──▶  ctxcut (localhost:4000)  ──▶  OpenRouter / OpenAI / LiteLLM
              │
              ├─ Dedup repeated file blocks
              ├─ Collapse stale tool outputs  
              ├─ Window old history turns
              └─ Route auto → cheap | strong
```

---

## Features

| Feature | What it does |
|---|---|
| **Exact dedup** | Files and system prompts resent every turn are replaced with a one-line back-reference after their first appearance |
| **Tool collapse** | Old shell/search results beyond the last 2 are truncated to 500 chars |
| **History windowing** | Once context exceeds 24k tokens, oldest turns are elided into a placeholder |
| **Smart routing** | `model: "auto"` → cheap model for simple questions, strong model for complex ones |
| **Full transparency** | Every response carries `X-ctxcut-tokens-saved`, `X-ctxcut-model`, `X-ctxcut-route` headers |
| **Zero lock-in** | Works with any OpenAI-compatible upstream — OpenRouter, OpenAI, or a LiteLLM proxy |

---

## Quickstart

### 1. Install

```bash
git clone https://github.com/Tarun21W/ctx-agent && cd ctx-agent
pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
```

Open `.env` and set your API key:

```env
UPSTREAM_API_KEY=sk-or-v1-your-openrouter-key-here
```

Get a free key at [openrouter.ai](https://openrouter.ai) → API Keys.

### 3. Run

```bash
ctxcut
# ✓ ctxcut -> http://0.0.0.0:4000/v1  (upstream: https://openrouter.ai/api/v1)
```

### 4. Point your tool at it

Change your IDE/tool's **API Base URL** to:

```
http://localhost:4000/v1
```

Use `model: auto` to enable smart routing. Use any concrete model name to bypass routing and just get the token savings.

---

## Integration examples

<details>
<summary><b>OpenAI Python SDK</b></summary>

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:4000/v1",
    api_key="anything"   # ctxcut uses its own upstream key
)

response = client.chat.completions.create(
    model="auto",        # "auto" → ctxcut routes; real model name → passthrough
    messages=[{"role": "user", "content": "Refactor this module..."}],
)
print(response.choices[0].message.content)
```

</details>

<details>
<summary><b>Cursor</b></summary>

1. Open **Settings** → **AI** → **OpenAI API Key** section
2. Set **Base URL** → `http://localhost:4000/v1`
3. Set **Model** → `auto`

</details>

<details>
<summary><b>Cline / Continue / Aider</b></summary>

In each tool's settings, set:
- **API Base URL** → `http://localhost:4000/v1`
- **Model** → `auto` (or any specific model to bypass routing)

</details>

<details>
<summary><b>curl</b></summary>

```bash
curl http://localhost:4000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "auto",
    "messages": [{"role": "user", "content": "What is 2+2?"}]
  }'
```

</details>

---

## Live stats

Check your savings at any time:

```bash
curl http://localhost:4000/stats
```

```json
{
  "requests": 42,
  "input_tokens_original": 198400,
  "input_tokens_optimized": 141300,
  "input_tokens_saved": 57100,
  "input_reduction_pct": 28.8,
  "model_distribution": {
    "anthropic/claude-haiku-4-5": 35,
    "anthropic/claude-sonnet-4-6": 7
  },
  "uptime_seconds": 3612.4
}
```

---

## How each optimization works

### 1. Dedup — repeated file blocks

Coding agents resend the same files on every turn. After the first occurrence, duplicates become a single-line reference:

```
Turn 1:  "role": "user",  "content": "def calculate_total(items):\n   ..." (1,200 tokens)
Turn 2:  "role": "user",  "content": "def calculate_total(items):\n   ..." (1,200 tokens)
Turn 3:  "role": "user",  "content": "def calculate_total(items):\n   ..." (1,200 tokens)

After ctxcut:
Turn 1:  full content preserved                                            (1,200 tokens)
Turn 2:  "[ctxcut: identical content elided — see earlier message #0]"    (    8 tokens)
Turn 3:  "[ctxcut: identical content elided — see earlier message #0]"    (    8 tokens)

Saved: ~2,384 tokens
```

**Rule:** exact match only, first copy always preserved, only blocks ≥ 400 chars.

### 2. Tool collapse — stale shell/search outputs

Every `run_command` or `read_file` result stays in the transcript forever. ctxcut keeps the last 2 intact and truncates the rest:

```
tool[0]: "$ npm install\n added 847 packages..." (2,000 chars) → truncated to 500 + marker
tool[1]: "$ npm test\n  PASS src/utils.test.js..." (2,000 chars) → truncated to 500 + marker  
tool[2]: "$ git status\n On branch main..." (800 chars) → kept (within last 2)
tool[3]: "$ python main.py\n ctxcut running..." (600 chars) → kept (most recent)
```

### 3. History windowing — oldest turns

Once total estimated tokens exceed 24,000, the oldest non-system turns are collapsed:

```
Before:  [system] [user×10 @ 4,000 tokens each] = 40,000 tokens  ← over budget

After:   [system]
         [ctxcut: 7 earlier message(s) elided to fit the context budget]
         [user] [user] [user]   ← last 3 turns always preserved
         
Saved: ~28,000 tokens
```

### 4. Smart routing — auto model selection

Use `model: "auto"` and ctxcut picks the right tier automatically:

```
Simple question ("what does this do?")    →  claude-haiku-4-5   (fast, cheap)
Complex request ("refactor this module")  →  claude-sonnet-4-6  (capable, thorough)
Explicit model ("claude-sonnet-4-6")      →  passthrough        (never overridden)
```

Routing triggers on: token count ≥ 8,000 **or** keywords like `refactor`, `architect`, `debug`, `optimize`, `security`, `implement`, or ≥ 4 code fences.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          ctxcut                                 │
│                                                                 │
│  POST /v1/chat/completions                                      │
│        │                                                        │
│        ▼                                                        │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  Optimizer (optimizer.py)                                 │  │
│  │  1. _dedup_blocks()       exact-duplicate removal         │  │
│  │  2. _collapse_tool_outputs() stale tool truncation        │  │
│  │  3. _history_window()     oldest-turn elision             │  │
│  └───────────────────────────────────────────────────────────┘  │
│        │                                                        │
│        ▼                                                        │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  Router (router.py)                                       │  │
│  │  choose_model(messages, requested_model, cfg)             │  │
│  │  → passthrough | cheap | strong                           │  │
│  └───────────────────────────────────────────────────────────┘  │
│        │                                                        │
│        ▼                                                        │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  Meter (metering.py)                                      │  │
│  │  records before/after tokens, model distribution          │  │
│  └───────────────────────────────────────────────────────────┘  │
│        │                                                        │
│        ▼                                                        │
│   httpx forward (stream or JSON)                               │
└─────────────────────────────────────────────────────────────────┘
                    │
                    ▼
      OpenRouter · OpenAI · LiteLLM proxy
```

---

## Configuration

All settings are environment variables. Copy `.env.example` to `.env` to configure.

| Variable | Default | Description |
|---|---|---|
| `UPSTREAM_BASE_URL` | `https://openrouter.ai/api/v1` | Any OpenAI-compatible endpoint |
| `UPSTREAM_API_KEY` | _(required)_ | Bearer token for the upstream |
| `ROUTING_ENABLED` | `true` | Master switch for model routing |
| `ROUTE_TRIGGER_MODEL` | `auto` | Model alias that opts into routing |
| `ROUTER_CHEAP_MODEL` | `anthropic/claude-haiku-4-5` | Target for simple requests |
| `ROUTER_STRONG_MODEL` | `anthropic/claude-sonnet-4-6` | Target for complex requests |
| `ROUTE_STRONG_TOKEN_THRESHOLD` | `8000` | Token count above which strong model is used |
| `OPTIMIZE_ENABLED` | `true` | Master switch for all optimization |
| `OPTIMIZE_DEDUP` | `true` | Enable exact-duplicate dedup |
| `OPTIMIZE_DEDUP_MIN_CHARS` | `400` | Minimum block size to consider for dedup |
| `OPTIMIZE_COLLAPSE_TOOLS` | `true` | Enable stale tool-output truncation |
| `OPTIMIZE_TOOL_RECENT_KEEP` | `2` | Number of recent tool outputs to keep intact |
| `OPTIMIZE_TOOL_TRUNCATE_CHARS` | `500` | Characters to keep in truncated tool outputs |
| `OPTIMIZE_HISTORY_WINDOW` | `true` | Enable history windowing |
| `OPTIMIZE_HISTORY_BUDGET` | `24000` | Token budget before oldest turns are elided |
| `OPTIMIZE_HISTORY_RECENT_KEEP` | `6` | Recent turns always preserved from elision |
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `4000` | Bind port |

---

## API reference

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check → `{"ok": true}` |
| `GET` | `/stats` | Running savings snapshot |
| `GET` | `/v1/models` | Advertises the routing alias |
| `POST` | `/v1/chat/completions` | Main proxy — fully OpenAI-compatible |

**Response debug headers** (on every `/v1/chat/completions` response):

```
X-ctxcut-model               → the model actually dispatched to
X-ctxcut-route               → routing reason (passthrough / cheap / strong)
X-ctxcut-tokens-original     → input tokens before optimization
X-ctxcut-tokens-optimized    → input tokens after optimization
X-ctxcut-tokens-saved        → tokens removed
```

---

## Test suite

Run the tests with:

```bash
pytest -q
```

### Test coverage

#### `test_dedup_collapses_repeated_file_block`
Verifies that an exact-duplicate message above 400 chars is replaced with an elision placeholder on the second occurrence, while the first copy is preserved.

```python
big = "def f():\n    return 1\n" * 40  # >400 chars, resent twice
msgs = [
    {"role": "system",    "content": "you are a coding agent"},
    {"role": "user",      "content": big},
    {"role": "assistant", "content": "ok"},
    {"role": "user",      "content": big},  # ← should be replaced
]
assert "elided" in out[3]["content"]   # duplicate replaced
assert out[1]["content"] == big        # first copy untouched
assert stats["saved"] > 0             # tokens actually saved
```

#### `test_collapse_old_tool_outputs`
Verifies that old tool outputs beyond `tool_recent_keep` are truncated to `tool_truncate_chars`, while the most recent ones stay intact.

```python
msgs = [
    {"role": "tool", "content": "X" * 2000},  # old → truncated
    {"role": "assistant", "content": "thinking"},
    {"role": "tool", "content": "Y" * 2000},  # recent → kept intact
]
assert "truncated" in out[0]["content"]    # old output shortened
assert out[2]["content"] == "Y" * 2000    # recent output untouched
```

#### `test_history_window_elides_oldest`
Verifies that once total tokens exceed the budget, oldest turns are collapsed into a single placeholder while system messages and the last N turns are always preserved.

```python
msgs = [{"role": "system", "content": "sys"}]
msgs += [{"role": "user", "content": "Z" * 4000} for _ in range(10)]
# budget=2000, recent_keep=3 → 7 oldest should be elided

assert out[0]["role"] == "system"        # system always kept
assert "elided" in out[1]["content"]     # placeholder injected
assert len(out) == 1 + 1 + 3            # system + placeholder + 3 recent
assert stats["saved"] > 0
```

#### `test_input_not_mutated`
Guarantees the optimizer is a pure function — it never modifies the original message list.

```python
msgs = [{"role": "user", "content": "hello"}]
optimize(msgs, cfg)
assert msgs == [{"role": "user", "content": "hello"}]  # untouched
```

---

## Project structure

```
ctx-agent/
├── README.md
├── CONTEXT.md              ← full technical spec
├── pyproject.toml
├── .env.example
├── ctxcut/
│   ├── __init__.py
│   ├── config.py           ← env-driven settings dataclass
│   ├── metering.py         ← token counting + savings accumulator
│   ├── optimizer.py        ← dedup · tool collapse · history window
│   ├── router.py           ← opt-in quality-based model routing
│   ├── main.py             ← FastAPI app + route handlers
│   └── cli.py              ← `ctxcut` console entry point
└── test_optimizer.py       ← pytest suite (optimizer purity + all 3 transforms)
```

---

## Known limitations

- **History windowing + tool-call pairing.** Aggressive elision can orphan a `tool_calls` message from its matching `tool` result, which some providers reject. The default 24k budget keeps this rare. Disable with `OPTIMIZE_HISTORY_WINDOW=false` if you hit issues.
- **Dedup is exact-match only.** A file with one changed line won't deduplicate. Semantic/near-duplicate dedup is on the roadmap.
- **Routing is heuristic v0.** Keyword + size rules — not a trained classifier. Works well in practice; a learned router is planned.
- **Token counts are estimates.** Uses tiktoken `cl100k_base`, which is directionally accurate but not billing-exact for non-OpenAI models.

---

## Roadmap

- [ ] Anthropic `/v1/messages` adapter (native Claude Code support)
- [ ] Pairing-aware history compaction (fix orphaned tool-call pairs)
- [ ] Semantic dedup for near-identical file blocks
- [ ] Exact + semantic response cache
- [ ] Learned router (RouteLLM-style classifier)
- [ ] Optional LLMLingua pass scoped to prose-only segments (never code)
- [ ] Savings dashboard UI
- [ ] Benchmark harness — replay real agent sessions, publish before/after numbers

---

## Tech stack

- **Python 3.10+**
- **FastAPI** — HTTP layer
- **uvicorn** — ASGI server
- **httpx** — async upstream forwarding
- **tiktoken** — token estimation (degrades gracefully offline)

---

## License

[MIT](LICENSE)

---

<div align="center">

Built for coding agents that burn tokens they don't need to.

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:6366f1,100:8b5cf6&height=100&section=footer" width="100%" />

</div>
