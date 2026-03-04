#!/bin/bash
# PC-代理覆盖脚本已改为由后端生成并保存，默认路径：scripts/iptables-overrides-generated.sh
# 使用方式：
#   1. 在 WebUI 中点击「应用 iptables 覆盖」或调用 POST /api/mappings/apply-iptables-overrides
#   2. 若配置 iptables_override_auto_apply=true，后端会自动执行生成的脚本（需 root/sudo）
#   3. 若未开启自动执行，可手动运行：sudo bash scripts/iptables-overrides-generated.sh
# 配置项见 backend app/config.py：iptables_override_auto_apply、iptables_override_script_path

if [ -f "$(dirname "$0")/iptables-overrides-generated.sh" ]; then
  exec sudo bash "$(dirname "$0")/iptables-overrides-generated.sh"
else
  echo "未找到生成的脚本，请先在 WebUI 中执行「应用 iptables 覆盖」生成脚本。" >&2
  exit 1
fi
