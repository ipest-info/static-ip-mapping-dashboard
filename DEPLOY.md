# GOST WebUI 部署指南

## 架构概览

GOST 在宿主机上运行透明代理（TPROXY 默认端口 `12345`，PC 覆盖为 `12346+`），WebUI 后端（FastAPI，`8000`）通过 MySQL 持久化并调用 GOST API；前端（Nginx，端口 `80`）负责反代 `/api` 到后端。MySQL 连接使用 `DATABASE_URL`（示例库可用 `docker compose --profile mysql up -d mysql` 启动）。

更多细节见 [设计文档.md](设计文档.md)。

## 前置条件

- Linux 宿主机（透明代理依赖 iptables）
- Docker 与 docker-compose
- 办公室与 ECS 内网连通
- 代理 IP 池（HTTP/SOCKS5，账密认证）

## Quick Start

### 1. 启动

```bash
cd /opt/workspaces/static_ip_proxy/static-ip-mapping-dashboard
./start.sh
```

### 2. 配置 iptables（两选一）

方式 A：仅默认 12345（不做 PC 固定）

```bash
sudo bash scripts/iptables-setup.sh
```

方式 B（推荐）：默认 12345 + PC-代理覆盖

在 WebUI「PC-代理映射」完成手动指定后，点击「应用 iptables 覆盖」，然后在宿主机执行：

```bash
sudo bash scripts/iptables-overrides-generated.sh
```

或执行：

```bash
sudo bash scripts/iptables-apply-overrides.sh
```

说明：生成的脚本自包含默认 12345 与覆盖端口 `12346+`。

### 3. 默认登录

`admin / admin123`

## 详情与排查

- 部署步骤、环境变量（`DATABASE_URL`、`IPTABLES_OVERRIDE_AUTO_APPLY`）、Excel/CSV 导入、iptables 清除与故障排查：见 [部署文档.md](部署文档.md)
- PC-代理映射原理与多端口/iptables 生成逻辑：见 [设计文档.md](设计文档.md)
- WebUI 页面操作与日常启停命令速查：见 [使用教程.md](使用教程.md)
