#!/bin/bash
# 一键停止：WebUI 前端、Backend、GOST（与 start.sh 对应）
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 1. 停止 WebUI 前端（Docker）==="
docker compose down 2>/dev/null && echo "前端已停止" || echo "前端未运行或已停止"

echo ""
echo "=== 2. 停止 Backend ==="
./scripts/stop-backend.sh

echo ""
echo "=== 3. 停止 GOST ==="
./scripts/stop-gost.sh

echo ""
echo "=== 4. 清理 iptables 规则 ==="
./scripts/iptables-clear.sh

echo ""
echo "=== 已全部停止 ==="
