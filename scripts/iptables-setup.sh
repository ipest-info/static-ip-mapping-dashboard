#!/bin/bash
# GOST 透明代理 iptables 规则
# 参考: https://gost.run/tutorials/redirect/
# 需 root 权限运行

set -e

GOST_PORT=12345
GOST_MARK=100

# 根据实际网络调整：忽略的网段
SKIP_NETS="127.0.0.0/8 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12"

echo "配置 GOST 透明代理 iptables 规则 (端口 $GOST_PORT, mark $GOST_MARK)"

# IPv4 routing
ip rule add fwmark 1 lookup 100 2>/dev/null || true
ip route add local default dev lo table 100 2>/dev/null || true

# TCP TPROXY
iptables -t mangle -N GOST 2>/dev/null || iptables -t mangle -F GOST
for net in $SKIP_NETS; do
  iptables -t mangle -A GOST -p tcp -d $net -j RETURN
done
iptables -t mangle -A GOST -p tcp -d 255.255.255.255/32 -j RETURN
iptables -t mangle -A GOST -p tcp -m mark --mark $GOST_MARK -j RETURN
iptables -t mangle -A GOST -p tcp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT
iptables -t mangle -A PREROUTING -p tcp -j GOST

# 本机流量 (OUTPUT)
iptables -t mangle -N GOST_LOCAL 2>/dev/null || iptables -t mangle -F GOST_LOCAL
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
