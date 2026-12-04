#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -d "$ROOT/youtube-uploader" ]; then
  UPLOADER_DIR="$ROOT/youtube-uploader"
elif [ -d "$ROOT/../youtube-uploader" ]; then
  UPLOADER_DIR="$(cd "$ROOT/../youtube-uploader" && pwd)"
else
  echo "❌ Не найдена папка youtube-uploader (ожидается в $ROOT/youtube-uploader)"
  exit 1
fi

PYTHON_BIN="$UPLOADER_DIR/venv/bin/python3"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="python3"
fi

# 1. Запускаем YouTube Uploader API (port 8000), если ещё не запущен
if ! lsof -i :8000 >/dev/null 2>&1; then
  echo "▶ Запуск YouTube Uploader API (http://localhost:8000)..."
  mkdir -p "$ROOT/temp"
  (cd "$UPLOADER_DIR" && nohup "$PYTHON_BIN" -m src.main server </dev/null > "$ROOT/temp/uploader.log" 2>&1 &)
  sleep 2
else
  echo "✓ YouTube Uploader API уже работает на http://localhost:8000"
fi

# 2. Запускаем единый дашборд AutoShorts (port 5173)
echo "▶ Запуск единого дашборда AutoShorts (http://localhost:5173)..."
cd "$ROOT/dashboard"
npm run dev
