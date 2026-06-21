"""ctxcut — an OpenAI-compatible proxy for coding agents.

Point any IDE/tool's base URL at this server (e.g. http://localhost:4000/v1).
Each /v1/chat/completions request is optimized (dedup, tool-output collapse,
history windowing), optionally routed to a model by difficulty, dispatched to
the configured upstream, and metered. Streaming is passed through transparently;
optimization happens on the request side, where the input-token savings live.
"""
import logging

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .config import CONFIG
from .metering import METER, count_messages
from .optimizer import optimize
from .router import choose_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s ctxcut %(message)s")
log = logging.getLogger("ctxcut")

app = FastAPI(title="ctxcut", version="0.1.0")


def _upstream_headers():
    return {
        "Authorization": f"Bearer {CONFIG.upstream_api_key}",
        "Content-Type": "application/json",
        # OpenRouter attribution headers (ignored by other providers).
        "HTTP-Referer": "https://github.com/your-org/ctxcut",
        "X-Title": "ctxcut",
    }


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/stats")
async def stats():
    return METER.snapshot()


@app.get("/v1/models")
async def models():
    # Advertise the routing alias so clients that probe /v1/models see it.
    return {"object": "list", "data": [{"id": CONFIG.route_trigger_model, "object": "model"}]}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    messages = body.get("messages", []) or []
    requested_model = body.get("model", "")
    stream = bool(body.get("stream", False))

    original_tokens = count_messages(messages)

    if CONFIG.optimize_enabled:
        messages, opt = optimize(messages, CONFIG)
    else:
        opt = {"before": original_tokens, "after": original_tokens, "saved": 0, "transforms": []}

    model, reason = choose_model(messages, requested_model, CONFIG)
    body["messages"] = messages
    body["model"] = model

    METER.record(opt["before"], opt["after"], model)
    log.info(
        "req model=%s route=%s saved=%d/%d tokens transforms=%s",
        model, reason, opt["saved"], opt["before"], ",".join(opt["transforms"]) or "none",
    )

    debug_headers = {
        "X-ctxcut-model": str(model),
        "X-ctxcut-route": reason,
        "X-ctxcut-tokens-original": str(opt["before"]),
        "X-ctxcut-tokens-optimized": str(opt["after"]),
        "X-ctxcut-tokens-saved": str(opt["saved"]),
    }
    url = CONFIG.upstream_base_url.rstrip("/") + "/chat/completions"

    if not stream:
        async with httpx.AsyncClient(timeout=600.0) as client:
            r = await client.post(url, headers=_upstream_headers(), json=body)
        return JSONResponse(status_code=r.status_code, content=r.json(), headers=debug_headers)

    async def event_stream():
        async with httpx.AsyncClient(timeout=600.0) as client:
            async with client.stream("POST", url, headers=_upstream_headers(), json=body) as r:
                async for chunk in r.aiter_bytes():
                    yield chunk

    return StreamingResponse(event_stream(), media_type="text/event-stream", headers=debug_headers)
