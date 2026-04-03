#!/bin/bash
# 启动 WebUI 前端（Docker）。Backend 需单独用 ./scripts/start-backend.sh 启动
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_DIR"

echo "启动 WebUI 前端 (Docker)..."
docker compose up -d

echo ""
echo "访问 http://localhost 打开管理界面（需确保 Backend 已启动: ./scripts/start-backend.sh）"
echo "默认登录: admin / admin123"
