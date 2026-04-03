#!/bin/bash
# 清除 GOST 透明代理 iptables 规则

GOST_MARK=100

echo "清除 GOST 透明代理 iptables 规则"

# 若有 PC-代理覆盖，PREROUTING 先跳 GOST_OVERRIDE，需一并清除
iptables -t mangle -D PREROUTING -p tcp -j GOST_OVERRIDE 2>/dev/null || true
iptables -t mangle -F GOST_OVERRIDE 2>/dev/null || true
iptables -t mangle -X GOST_OVERRIDE 2>/dev/null || true

iptables -t mangle -D PREROUTING -p tcp -m socket -j DIVERT 2>/dev/null || true
iptables -t mangle -F DIVERT 2>/dev/null || true
iptables -t mangle -X DIVERT 2>/dev/null || true

iptables -t mangle -D PREROUTING -p tcp -j GOST 2>/dev/null || true
iptables -t mangle -F GOST 2>/dev/null || true
iptables -t mangle -X GOST 2>/dev/null || true

iptables -t mangle -D OUTPUT -p tcp -j GOST_LOCAL 2>/dev/null || true
iptables -t mangle -F GOST_LOCAL 2>/dev/null || true
iptables -t mangle -X GOST_LOCAL 2>/dev/null || true

ip rule del fwmark 1 lookup 100 2>/dev/null || true
ip route del local default dev lo table 100 2>/dev/null || true

echo "规则已清除"
