#!/bin/bash
# 启动后台管理（Docker）
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_DIR"

echo "启动 WebUI (backend + frontend)..."
docker compose up -d

echo ""
echo "访问 http://localhost 打开管理界面"
echo "默认登录: admin / admin123"
