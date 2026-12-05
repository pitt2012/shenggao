#!/usr/bin/env bash
# Compile macapp/ into 声稿.app and install it.
# Sources: App.swift, Info.plist, icon.icns, 声稿.entitlements.
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "声稿.app 要在 macOS 上编译（需要 swiftc 和 codesign）。" >&2
  exit 1
fi
if [[ "$(uname -m)" != "arm64" ]]; then
  echo "这个脚本按 Apple Silicon（arm64）编译，与 Info.plist 里的本机应用一致。" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/macapp"
APP_NAME="声稿"
DEST="${SHENGGAO_APP_DEST:-/Applications/${APP_NAME}.app}"

for required in "$SRC/App.swift" "$SRC/Info.plist" "$SRC/icon.icns" "$SRC/声稿.entitlements"; do
  if [[ ! -f "$required" ]]; then
    echo "缺少 $required" >&2
    exit 1
  fi
done

if command -v xcrun >/dev/null 2>&1; then
  SWIFT=(xcrun --sdk macosx swiftc)
elif command -v swiftc >/dev/null 2>&1; then
  SWIFT=(swiftc)
else
  echo "找不到 swiftc。请先安装 Xcode 命令行工具：xcode-select --install" >&2
  exit 1
fi

# App.swift treats an executable start.sh as the mark of the project folder.
chmod +x "$ROOT/start.sh"

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/shenggao-app.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
BUNDLE="$STAGE/${APP_NAME}.app"
mkdir -p "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
cp "$SRC/Info.plist" "$BUNDLE/Contents/Info.plist"
cp "$SRC/icon.icns" "$BUNDLE/Contents/Resources/icon.icns"

# @main needs -parse-as-library. The deployment target matches LSMinimumSystemVersion.
"${SWIFT[@]}" \
  -parse-as-library \
  -O \
  -target arm64-apple-macos12.0 \
  -framework Cocoa \
  -framework WebKit \
  -o "$BUNDLE/Contents/MacOS/${APP_NAME}" \
  "$SRC/App.swift"

if ! rm -rf "$DEST"; then
  echo "无法写入 $DEST。可改安装位置，例如：" >&2
  echo "  SHENGGAO_APP_DEST=\"\$HOME/Applications/${APP_NAME}.app\" $0" >&2
  exit 1
fi
mkdir -p "$(dirname "$DEST")"
ditto "$BUNDLE" "$DEST"

# Ad-hoc signature. The entitlements file declares microphone and local network.
codesign --force --sign - \
  --entitlements "$SRC/声稿.entitlements" \
  "$DEST"
codesign --verify --verbose=2 "$DEST"

# App.swift reads this before the Documents/ChatGPT fallback.
MARKER_DIR="$HOME/Library/Application Support/shenggao"
mkdir -p "$MARKER_DIR"
printf '%s\n' "$ROOT" > "$MARKER_DIR/project-path.txt"

echo "已安装：$DEST"
echo "项目路径：$MARKER_DIR/project-path.txt"
echo "标识：local.shenggao.app"
echo "打开「声稿」前，请先在这个目录准备好 .venv，并在 frontend 里执行过 npm run build。"
