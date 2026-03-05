#!/bin/bash
# 停止本地 Backend（按 PID 文件或端口 8000）
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PID_FILE="$PROJECT_DIR/logs/backend.pid"

if [ -f "$PID_FILE" ]; then
  pid=$(cat "$PID_FILE")
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    echo "已停止 Backend (PID: $pid)"
  else
    echo "Backend 进程 $pid 已不存在"
  fi
  rm -f "$PID_FILE"
  exit 0
fi

# 无 PID 文件时按端口 8000 查找
if command -v ss >/dev/null 2>&1; then
  pid=$(ss -tlnp 2>/dev/null | awk -v port=":8000" '$4 ~ port { gsub(/.*pid=/, "", $6); gsub(/,.*/, "", $6); print $6; exit }')
elif command -v lsof >/dev/null 2>&1; then
  pid=$(lsof -t -i :8000 2>/dev/null | head -1)
else
  pid=""
fi
if [ -n "$pid" ]; then
  kill "$pid" 2>/dev/null && echo "已停止 Backend (PID: $pid, 端口 8000)" || true
else
  echo "未发现 Backend 进程（端口 8000 无监听）"
fi
