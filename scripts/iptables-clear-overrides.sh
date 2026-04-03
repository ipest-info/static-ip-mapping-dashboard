#!/bin/bash
# 移除 PC-代理覆盖链，全部流量恢复走默认 12345
# 需 root 权限

set -e

echo "移除 GOST_OVERRIDE 链..."
iptables -t mangle -D PREROUTING -p tcp -j GOST_OVERRIDE 2>/dev/null || true
iptables -t mangle -F GOST_OVERRIDE 2>/dev/null || true
iptables -t mangle -X GOST_OVERRIDE 2>/dev/null || true
echo "PC-代理覆盖规则已清除"
