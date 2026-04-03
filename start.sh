#!/bin/bash
# 一键启动：GOST + 后台管理
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

mkdir -p logs
echo "=== 1. 启动 GOST（后台运行）==="
nohup ./scripts/start-gost.sh >> logs/gost.log 2>&1 &
GOST_PID=$!
sleep 2
if ! kill -0 $GOST_PID 2>/dev/null; then
  echo "GOST 启动失败，查看 logs/gost.log"
  exit 1
fi
echo "GOST 已启动 (PID: $GOST_PID)"

echo ""

echo "=== 2. 启动 WebUI 前端（Docker）==="
./scripts/start-webui.sh

echo ""
echo "=== 3. 启动 Backend（venv/conda）==="
./scripts/start-backend.sh -d
sleep 2
if [ -f logs/backend.pid ] && kill -0 "$(cat logs/backend.pid)" 2>/dev/null; then
  echo "Backend 已启动 (端口 8000)"
else
  echo "Backend 启动可能失败，查看 logs/backend.log 或执行 ./scripts/start-backend.sh 前台排查"
fi

echo ""
echo "=== 启动完成 ==="
echo "GOST: 透明代理 12345, API 1081"
echo "WebUI: http://localhost (admin / admin123)"
echo ""
echo "停止 GOST: kill $GOST_PID 或 ./scripts/stop-gost.sh"
echo "停止 Backend: ./scripts/stop-backend.sh"
echo "停止前端: docker compose down"
