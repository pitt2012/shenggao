from __future__ import annotations

import logging
import os
import sys


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    import uvicorn

    port = int(os.environ.get("SHENGGAO_PORT", "8741"))
    host = os.environ.get("SHENGGAO_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        print("声稿只监听本机，避免设置里的密钥被局域网访问。", file=sys.stderr)
        host = "127.0.0.1"
    print(f"声稿已启动：http://127.0.0.1:{port}", flush=True)
    print("按 Ctrl+C 停止。录音和转写都留在这台电脑上。", flush=True)
    uvicorn.run(
        "shenggao.api:create_app",
        factory=True,
        host=host,
        port=port,
        log_level="info",
    )
