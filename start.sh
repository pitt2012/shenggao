#!/usr/bin/env bash
# 启动声稿：安装依赖、构建界面，并在本机打开服务。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PORT="${SHENGGAO_PORT:-8741}"
MODE="${1:-}"

# Prefer a 3.11+ interpreter. On a Mac, /usr/bin/python3 is often 3.9 and
# would hide a newer python3.12 that was installed later.
PYTHON=""
for candidate in python3.12 python3.11 python3.13 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
    PYTHON="$candidate"
    break
  fi
done
if [[ -z "$PYTHON" ]]; then
  echo "没有找到 Python 3.11 或 3.12。请从 https://www.python.org/downloads/macos/ 安装 Python 3.12，安装时勾选 Add python to PATH。装完后重新打开终端，再运行 ./start.sh。" >&2
  if command -v python3 >/dev/null 2>&1; then
    echo "当前 python3 是 $($(command -v python3) --version 2>&1)。" >&2
  fi
  exit 1
fi

if [[ ! -d .venv ]]; then
  if ! "$PYTHON" -m venv .venv; then
    echo "无法创建 Python 虚拟环境。请安装 python.org 或 Homebrew 的 Python 3.12 后再运行 ./start.sh。" >&2
    exit 1
  fi
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip

EXTRAS="cpu,dev"
if [[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]]; then
  EXTRAS="apple,cpu,dev"
fi

if [[ "$EXTRAS" == "apple,cpu,dev" ]]; then
  if ! python -m pip install -e ".[${EXTRAS}]"; then
    echo "mlx-whisper 没有安装成功，改为安装 CPU 引擎 faster-whisper。" >&2
    python -m pip install -e ".[cpu,dev]"
  fi
else
  python -m pip install -e ".[cpu,dev]"
fi

# frontend/dist is gitignored. A fresh clone has no built UI, so Node.js 20+
# is required until `npm run build` has produced frontend/dist. If that
# index.html is already present and newer than the sources, it is reused.
need_ui_build=0
if [[ ! -f frontend/dist/index.html ]]; then
  need_ui_build=1
elif find frontend/src frontend/public frontend/index.html -newer frontend/dist/index.html | grep -q .; then
  need_ui_build=1
fi

if [[ "$need_ui_build" == "1" ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    if [[ -f frontend/dist/index.html ]]; then
      echo "没有找到 npm，继续使用已经构建好的界面。"
    else
      echo "需要 Node.js 20 或更新版本来构建界面。安装 Node 后再运行 ./start.sh。" >&2
      exit 1
    fi
  else
    if [[ ! -d frontend/node_modules ]]; then
      (cd frontend && npm ci)
    fi
    (cd frontend && npm run build)
  fi
fi

export SHENGGAO_PORT="$PORT"
URL="http://127.0.0.1:${PORT}"

if [[ "$MODE" == "--dev" ]]; then
  echo "界面开发地址：http://127.0.0.1:8742"
  echo "接口地址：${URL}"
  (cd frontend && npm run dev) &
  FRONT_PID=$!
  trap 'kill "$FRONT_PID" >/dev/null 2>&1 || true' EXIT
  if [[ "$(uname -s)" == "Darwin" ]]; then
    (sleep 1.2 && open "http://127.0.0.1:8742") >/dev/null 2>&1 &
  fi
  exec python -m shenggao
fi

echo "声稿：${URL}"
if [[ "$MODE" != "--no-browser" && "$(uname -s)" == "Darwin" ]]; then
  (sleep 1 && open "$URL") >/dev/null 2>&1 &
fi
exec python -m shenggao
