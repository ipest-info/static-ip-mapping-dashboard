#!/bin/bash
# GOST 透明代理 iptables 规则（TPROXY TCP）
# 参考: https://gost.run/tutorials/redirect/#__tabbed_5_2
# 需 root 权限运行

set -e

GOST_PORT=12345
GOST_MARK=100

# 根据实际网络调整：忽略的网段（含局域网，避免二次拦截）
SKIP_NETS="127.0.0.0/8 192.168.0.0/16"
# 始终放行且不转发到透明代理的端口：SSH、Web、GOST API、Backend
SKIP_PORTS="22,80,8000,18081"

echo "配置 GOST 透明代理 iptables 规则 (端口 $GOST_PORT, mark $GOST_MARK)"

# 始终允许上述端口入站，且不转发到透明代理
iptables -t filter -C INPUT -p tcp -m multiport --dports $SKIP_PORTS -j ACCEPT 2>/dev/null || iptables -t filter -I INPUT 1 -p tcp -m multiport --dports $SKIP_PORTS -j ACCEPT

# IPv4 routing（TPROXY 用）
ip rule add fwmark 1 lookup 100 2>/dev/null || true
ip route add local default dev lo table 100 2>/dev/null || true

# DIVERT：已有连接的包打 mark 1 并放行，避免被 TPROXY 二次拦截（文档要求先于 GOST）
iptables -t mangle -N DIVERT 2>/dev/null || iptables -t mangle -F DIVERT
iptables -t mangle -A DIVERT -j MARK --set-mark 1
iptables -t mangle -A DIVERT -j ACCEPT
iptables -t mangle -C PREROUTING -p tcp -m socket -j DIVERT 2>/dev/null || iptables -t mangle -I PREROUTING 1 -p tcp -m socket -j DIVERT

# TCP TPROXY（SSH/80/8000/18081 不转发到 GOST，直接放行）
iptables -t mangle -N GOST 2>/dev/null || iptables -t mangle -F GOST
iptables -t mangle -A GOST -p tcp -m multiport --dports $SKIP_PORTS -j RETURN
for net in $SKIP_NETS; do
  iptables -t mangle -A GOST -p tcp -d $net -j RETURN
done
iptables -t mangle -A GOST -p tcp -d 255.255.255.255/32 -j RETURN
iptables -t mangle -A GOST -p tcp -m mark --mark $GOST_MARK -j RETURN
iptables -t mangle -A GOST -p tcp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT
iptables -t mangle -A PREROUTING -p tcp -j GOST

# 本机流量 (OUTPUT)，SSH/80/8000/18081 不经过 GOST
iptables -t mangle -N GOST_LOCAL 2>/dev/null || iptables -t mangle -F GOST_LOCAL
iptables -t mangle -A GOST_LOCAL -p tcp -m multiport --dports $SKIP_PORTS -j RETURN
for net in $SKIP_NETS; do
  iptables -t mangle -A GOST_LOCAL -p tcp -d $net -j RETURN
done
iptables -t mangle -A GOST_LOCAL -p tcp -d 255.255.255.255/32 -j RETURN
iptables -t mangle -A GOST_LOCAL -p tcp -m mark --mark $GOST_MARK -j RETURN
iptables -t mangle -A GOST_LOCAL -p tcp -j MARK --set-mark 1
iptables -t mangle -A OUTPUT -p tcp -j GOST_LOCAL

# UDP TPROXY (若需 UDP 代理，取消下行注释并配置 GOST redu 服务)
# iptables -t mangle -A GOST -p udp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT

echo "iptables 规则配置完成"
