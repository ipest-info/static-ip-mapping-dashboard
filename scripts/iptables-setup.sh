#!/bin/bash
# GOST 透明代理 iptables 规则（TPROXY TCP）
# 参考: https://gost.run/tutorials/redirect/#__tabbed_5_2
# 需 root 权限运行

set -e

GOST_PORT=12345
GOST_MARK=100

# 设为 0 则不对本机出站 TCP 做透明代理（仅 PREROUTING 上经本机转发的流量仍 TPROXY；网关与本机 Python/后端同机时需直连外网/代理池时可关闭）
IPTABLES_LOCAL_OUTPUT_TPROXY=${IPTABLES_LOCAL_OUTPUT_TPROXY:-1}

# 仅目标为本机 IP 的流量不经过 GOST（发往其它地址的流量包括局域网都经 GOST 转发）
# 自动从本机网卡获取 IPv4 地址并加入跳过列表；也可在下方手动追加 SKIP_NETS
SKIP_NETS="127.0.0.0/8 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12"
while read -r ip; do
  [ -n "$ip" ] && SKIP_NETS="$SKIP_NETS $ip"
done < <(ip -4 addr show scope global 2>/dev/null | grep -oE 'inet [0-9.]+' | awk '{print $2}')
# 若无 ip 命令或需手动指定，可改为例如: SKIP_NETS="127.0.0.0/8 192.168.1.100"

echo "配置 GOST 透明代理 iptables 规则 (端口 $GOST_PORT, mark $GOST_MARK)"

# IPv4 策略路由（TPROXY 用）
ip rule add fwmark 1 lookup 100 2>/dev/null || true
ip route add local default dev lo table 100 2>/dev/null || true

# DIVERT：已有连接的包打 mark 1 并放行，避免被 TPROXY 二次拦截（文档要求先于 GOST）
iptables -t mangle -N DIVERT 2>/dev/null || iptables -t mangle -F DIVERT
iptables -t mangle -A DIVERT -j MARK --set-mark 1
iptables -t mangle -A DIVERT -j ACCEPT
iptables -t mangle -C PREROUTING -p tcp -m socket -j DIVERT 2>/dev/null || iptables -t mangle -I PREROUTING 1 -p tcp -m socket -j DIVERT

# TCP TPROXY（仅目标为本机 IP 的流量不转发，其余包括发往局域网的都经 GOST）
iptables -t mangle -N GOST 2>/dev/null || iptables -t mangle -F GOST
for net in $SKIP_NETS; do
  iptables -t mangle -A GOST -p tcp -d $net -j RETURN
done
iptables -t mangle -A GOST -p tcp -d 255.255.255.255/32 -j RETURN
iptables -t mangle -A GOST -p tcp -m mark --mark $GOST_MARK -j RETURN
iptables -t mangle -A GOST -p tcp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT
iptables -t mangle -A PREROUTING -p tcp -j GOST

# 本机流量 (OUTPUT)；关闭时不挂接 OUTPUT（本机进程直连外网不再进 TPROXY）
if [ "$IPTABLES_LOCAL_OUTPUT_TPROXY" != "0" ]; then
  iptables -t mangle -N GOST_LOCAL 2>/dev/null || iptables -t mangle -F GOST_LOCAL
  for net in $SKIP_NETS; do
    iptables -t mangle -A GOST_LOCAL -p tcp -d $net -j RETURN
  done
  iptables -t mangle -A GOST_LOCAL -p tcp -d 255.255.255.255/32 -j RETURN
  iptables -t mangle -A GOST_LOCAL -p tcp -m mark --mark $GOST_MARK -j RETURN
  iptables -t mangle -A GOST_LOCAL -p tcp -j MARK --set-mark 1
  iptables -t mangle -C OUTPUT -p tcp -j GOST_LOCAL 2>/dev/null || iptables -t mangle -A OUTPUT -p tcp -j GOST_LOCAL
else
  iptables -t mangle -D OUTPUT -p tcp -j GOST_LOCAL 2>/dev/null || true
fi

# UDP TPROXY (若需 UDP 代理，取消下行注释并配置 GOST redu 服务)
# iptables -t mangle -A GOST -p udp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT

echo "iptables 规则配置完成"
