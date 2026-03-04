# GOST WebUI 部署指南

## 架构概览

- **GOST**：透明代理，监听 12345（TPROXY），API 18081
- **gost-webui 后端**：Python FastAPI，端口 8000，SQLite 持久化，调用 GOST API
- **gost-webui 前端**：Vue + Element Plus，Nginx 端口 80，代理 /api 到后端
- **数据**：`./data` 挂载至后端容器，SQLite 数据库持久化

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
./scripts/start-gost.sh   # 后台启动 GOST（监听 18081 API、12345 透明代理）
./scripts/start-webui.sh  # 或 docker compose up -d
```

### 1.4 配置宿主机 iptables

GOST 使用 `network_mode: host`，透明代理需在宿主机配置 iptables 将流量重定向到 12345 端口：

```bash
sudo bash scripts/iptables-setup.sh
```

根据需要编辑 `scripts/iptables-setup.sh` 中的 `SKIP_NETS`（不代理的网段）。

### 1.5 PC-代理映射生效（可选）

在 WebUI「PC-代理映射」中为某 PC 手动指定代理后，需生成并执行 iptables 覆盖脚本，流量才会真实走指定代理：

- 在 WebUI 调用「应用 iptables 覆盖」（或 POST `/api/mappings/apply-iptables-overrides`）。后端会**生成完整脚本**并保存到配置路径（默认 `scripts/iptables-overrides-generated.sh`）。
- 配置项（见 2. 环境变量）：
  - **iptables_override_auto_apply**：为 `true` 时，应用覆盖时由 Python 自动执行生成的脚本（需宿主机上运行后端且能无密码 sudo）。
  - **iptables_override_script_path**：生成的脚本保存路径。
- 若未开启自动执行，可手动运行：`sudo bash scripts/iptables-overrides-generated.sh`（或执行 `scripts/iptables-apply-overrides.sh`，会转而执行上述生成脚本）。清除覆盖规则：`sudo bash scripts/iptables-clear-overrides.sh`。

### 1.6 验证

- 访问 http://宿主机IP 打开 WebUI
- 默认登录：admin / admin123
- 上传 Excel 批量导入代理节点（列：地址、端口、协议、账号、密码）
- 从办公室 PC 访问 https://api.ipify.org 检查出口 IP

## 2. 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| GOST_API_URL | GOST API 地址 | http://127.0.0.1:18081 |
| GOST_API_USER | GOST API 用户 | user |
| GOST_API_PASS | GOST API 密码 | pass |
| ADMIN_USER | WebUI 登录用户名 | admin |
| ADMIN_PASSWORD | WebUI 登录密码 | admin123 |
| SECRET_KEY | JWT 密钥 | change-me-in-production |
| iptables_override_auto_apply | 应用覆盖时是否自动执行生成的 iptables 脚本（需 root/sudo） | false |
| iptables_override_script_path | 生成的 iptables 覆盖脚本保存路径 | ./scripts/iptables-overrides-generated.sh |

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
# 仅清除 PC 覆盖规则
sudo bash scripts/iptables-clear-overrides.sh
# 清除全部 GOST 规则（若存在）
sudo bash scripts/iptables-clear.sh
```

## 5. 故障排查

- **登录失败 / 无法连接服务器**：前端通过 `backend:8000` 访问后端。请确认后端容器已启动。
- **同步到 GOST 返回 502**：后端调用 GOST API 失败，通常是 GOST 未启动。先执行 `./scripts/start-gost.sh` 或 `./start.sh`，确认 GOST 监听 18081 端口。可用 `curl -u user:pass http://127.0.0.1:18081/api/config` 验证。
- **GOST API 连接失败**：后端通过 `GOST_API_URL`（默认 `http://127.0.0.1:18081`）访问 GOST。使用 `network_mode: host` 时本机 GOST 用 127.0.0.1 即可；若 GOST 在另一台机器，改为实际 IP。
- **透明代理不生效**：确认 iptables 已配置，且办公室流量路由到本机
- **导入失败**：检查 Excel 格式，确保有「地址」「端口」列
