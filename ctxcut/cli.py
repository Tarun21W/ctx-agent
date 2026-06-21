"""Console entry point: `ctxcut` launches the proxy."""
import uvicorn

from .config import CONFIG


def cli():
    print(f"ctxcut -> http://{CONFIG.host}:{CONFIG.port}/v1  (upstream: {CONFIG.upstream_base_url})")
    uvicorn.run("ctxcut.main:app", host=CONFIG.host, port=CONFIG.port, reload=False)


if __name__ == "__main__":
    cli()
