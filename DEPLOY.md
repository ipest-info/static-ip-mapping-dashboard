# GOST WebUI 部署指南

## 架构概览

- **GOST**：透明代理，默认端口 12345（TPROXY），API 1081；PC 覆盖时另监听 12346、12347…（每代理一端口）
- **gost-webui 后端**：Python FastAPI，端口 8000，MySQL 持久化，调用 GOST API
- **gost-webui 前端**：Vue + Element Plus，Nginx 端口 80，代理 /api 到后端
- **数据**：MySQL（可用 `docker compose --profile mysql up -d mysql` 启动示例库）；连接串见环境变量 `DATABASE_URL` 或 `MYSQL_*`

设计细节见 [设计文档.md](设计文档.md)。

## 前置条件

- Linux 宿主机（透明代理依赖 iptables）
- Docker 与 docker-compose
- 办公室与 ECS 内网连通
- 代理 IP 池（HTTP/SOCKS5，账密认证）

## 1. 部署步骤

### 1.1 克隆并进入项目

```bash
cd /opt/workspaces/static_ip_proxy/gost-webui
```

### 1.2 配置 GOST API 凭证

编辑 `gost/gost.yml`，修改 `api.auth` 中的 username/password。

编辑 `docker-compose.yml`，将后端环境的 `GOST_API_USER`、`GOST_API_PASS` 与 gost 一致。

### 1.3 启动 GOST 与容器

GOST 需在宿主机单独启动（非容器）：

```bash
# 一键启动：GOST + WebUI
./start.sh
```

或分步执行：

```bash
./scripts/start-gost.sh   # 后台启动 GOST（API 1081，透明代理 12345 及 12346+）
./scripts/start-webui.sh # 或 docker compose up -d
```

### 1.4 配置宿主机 iptables

透明代理需在宿主机配置 iptables，将流量 TPROXY 到 GOST。两种方式二选一：

**方式 A：仅默认 12345（不做 PC 覆盖）**

```bash
sudo bash scripts/iptables-setup.sh
```

根据需要编辑 `scripts/iptables-setup.sh` 中的 `SKIP_NETS`（不代理的网段）。

**方式 B：默认 12345 + PC-代理覆盖（推荐）**

在 WebUI「PC-代理映射」中完成手动指定后，点击「应用 iptables 覆盖」。后端会生成**自包含**脚本（默认 12345 + 覆盖 12346+），保存到 `scripts/iptables-overrides-generated.sh`。再在宿主机执行：

```bash
sudo bash scripts/iptables-overrides-generated.sh
```

或执行 `sudo bash scripts/iptables-apply-overrides.sh`（会调用上述生成脚本）。无需先执行 `iptables-setup.sh`，因生成脚本已含默认 12345 的完整配置。

### 1.5 PC-代理映射（可选）

在 WebUI「PC-代理映射」中为某 PC 手动指定代理后，需生成并执行 iptables 脚本，该 PC 的流量才会固定走指定代理：

1. 添加 PC IP/网段，在「绑定代理」下拉中选择要固定的代理（不选则为 Hash 自动分配）。
2. 点击页面头部 **「应用 iptables 覆盖」**。后端会生成完整脚本并保存；若已开启自动执行（见下方环境变量），则会自动执行，否则需在宿主机手动运行 `sudo bash scripts/iptables-overrides-generated.sh`。
3. 清除覆盖规则：`sudo bash scripts/iptables-clear-overrides.sh`（仅移除覆盖链，默认 12345 仍由既有 GOST 链处理）。

### 1.6 验证

- 访问 http://宿主机IP 打开 WebUI
- 默认登录：admin / admin123
- 上传 Excel 批量导入代理节点（列：地址、端口、协议、账号、密码），点击「同步到 GOST」
- 从办公室 PC 访问 https://api.ipify.org 检查出口 IP；若配置了 PC 覆盖，可验证指定 PC 的出口是否与绑定代理一致

## 2. 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| GOST_API_URL | GOST API 地址 | http://127.0.0.1:1081 |
| GOST_API_USER | GOST API 用户 | user |
| GOST_API_PASS | GOST API 密码 | pass |
| ADMIN_USER | WebUI 登录用户名 | admin |
| ADMIN_PASSWORD | WebUI 登录密码 | admin123 |
| SECRET_KEY | JWT 密钥 | change-me-in-production |
| IPTABLES_OVERRIDE_AUTO_APPLY | 应用覆盖时是否自动执行生成的 iptables 脚本（需 root/sudo） | false |
| IPTABLES_OVERRIDE_SCRIPT_PATH | 生成的 iptables 脚本保存路径 | ./scripts/iptables-overrides-generated.sh |

## 3. Excel 导入格式

参考 `docs/proxy-template.csv`，用 Excel 打开后另存为 .xlsx 使用。

| 地址 | 端口 | 协议 | 账号 | 密码 |
|------|------|------|------|------|
| proxy1.example.com | 8080 | http | user1 | pass1 |
| 192.168.1.100 | 1080 | socks5 | user2 | pass2 |

- 必填：地址、端口
- 可选：协议（http/https/socks5，默认 http）、账号、密码

## 4. 清除 iptables

```bash
# 仅清除 PC 覆盖规则（恢复全部流量走默认 12345）
sudo bash scripts/iptables-clear-overrides.sh

# 清除全部 GOST 相关规则（若存在 scripts/iptables-clear.sh）
sudo bash scripts/iptables-clear.sh
```

## 5. 故障排查

- **登录失败 / 无法连接服务器**：确认后端容器已启动；前端通过 Nginx 代理 /api 到后端。
- **同步到 GOST 返回 502**：GOST 未启动或不可达。先执行 `./scripts/start-gost.sh` 或 `./start.sh`，用 `curl -u user:pass http://127.0.0.1:1081/api/config` 验证。
- **GOST API 连接失败**：后端使用 `GOST_API_URL`（默认 `http://127.0.0.1:1081`）。`network_mode: host` 时本机 GOST 用 127.0.0.1；GOST 在别机时改为实际 IP。
- **透明代理不生效**：确认已执行 iptables 脚本（`iptables-setup.sh` 或生成的 `iptables-overrides-generated.sh`），且办公室流量能路由到本机。
- **PC 覆盖不生效**：确认已在 WebUI 点击「应用 iptables 覆盖」且脚本已在宿主机执行（或开启自动执行）；若未开自动执行，需手动 `sudo bash scripts/iptables-overrides-generated.sh`。
- **导入失败**：检查 Excel 是否包含「地址」「端口」列。
