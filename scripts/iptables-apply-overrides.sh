#!/bin/bash
# 从 WebUI API 拉取 PC-代理覆盖规则并写入 iptables（需先执行 iptables-setup.sh）
# 需 root 权限；依赖 curl。可选：jq 或 python3 解析 JSON
# 用法: sudo bash scripts/iptables-apply-overrides.sh

set -e

WEBUI_URL="${GOST_WEBUI_URL:-http://127.0.0.1}"
ADMIN_USER="${GOST_WEBUI_ADMIN_USER:-admin}"
ADMIN_PASS="${GOST_WEBUI_ADMIN_PASSWORD:-admin123}"
GOST_MARK=100

echo "拉取 PC-代理覆盖规则: $WEBUI_URL (用户: $ADMIN_USER)"

TOKEN=$(curl -s -X POST "$WEBUI_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"$ADMIN_USER\",\"password\":\"$ADMIN_PASS\"}" | \
  python3 -c "import sys,json; print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null || true)

if [ -z "$TOKEN" ]; then
  echo "错误: 无法获取登录 token，请检查 WebUI 地址与账号密码" >&2
  exit 1
fi

JSON=$(curl -s -H "Authorization: Bearer $TOKEN" "$WEBUI_URL/api/mappings/iptables-overrides")
BASE_PORT=$(echo "$JSON" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('base_port',12346))" 2>/dev/null || echo "12346")
OVERRIDES=$(echo "$JSON" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for r in d.get('overrides', []):
    print(r.get('source',''), r.get('proxy_index',0))
" 2>/dev/null || true)

# 创建或清空 GOST_OVERRIDE 链
iptables -t mangle -N GOST_OVERRIDE 2>/dev/null || iptables -t mangle -F GOST_OVERRIDE

while IFS= read -r line; do
  [ -z "$line" ] && continue
  source=$(echo "$line" | awk '{print $1}')
  idx=$(echo "$line" | awk '{print $2}')
  [ -z "$source" ] && continue
  port=$((BASE_PORT + idx))
  iptables -t mangle -A GOST_OVERRIDE -p tcp -s "$source" -j TPROXY --tproxy-mark 0x1/0x1 --on-port "$port"
  echo "  规则: -s $source -> 端口 $port (proxy_index=$idx)"
done <<< "$OVERRIDES"

# 未匹配覆盖的流量走默认链
iptables -t mangle -A GOST_OVERRIDE -p tcp -j GOST

# 将 GOST_OVERRIDE 插入到 PREROUTING 首位（若尚未存在）
if ! iptables -t mangle -C PREROUTING -p tcp -j GOST_OVERRIDE 2>/dev/null; then
  iptables -t mangle -I PREROUTING 1 -p tcp -j GOST_OVERRIDE
  echo "已插入 PREROUTING -> GOST_OVERRIDE"
fi

echo "PC-代理覆盖规则已应用"
