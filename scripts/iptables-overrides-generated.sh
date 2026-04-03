#!/bin/bash
# 由 WebUI 自动生成，请勿手改。PC-代理覆盖：源 IP 匹配的流量 TPROXY 到 12346+proxy_index。
# 需先执行 iptables-setup.sh；本脚本需 root 运行。
set -e

iptables -t mangle -N GOST_OVERRIDE 2>/dev/null || iptables -t mangle -F GOST_OVERRIDE

iptables -t mangle -A GOST_OVERRIDE -p tcp -s "192.168.1.1" -j TPROXY --tproxy-mark 0x1/0x1 --on-port 12346
iptables -t mangle -A GOST_OVERRIDE -p tcp -s "192.168.1.2" -j TPROXY --tproxy-mark 0x1/0x1 --on-port 12347

# 未匹配覆盖的流量走默认链
iptables -t mangle -A GOST_OVERRIDE -p tcp -j GOST

# 将 GOST_OVERRIDE 插入到 PREROUTING 首位（若尚未存在）
if ! iptables -t mangle -C PREROUTING -p tcp -j GOST_OVERRIDE 2>/dev/null; then
  iptables -t mangle -I PREROUTING 1 -p tcp -j GOST_OVERRIDE
fi

echo "PC-代理覆盖规则已应用"