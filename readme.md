# GOST WebUI - 静态代理 IP 池管理

办公室 PC 通过透明代理访问国际互联网，支持一对一或 N 对一静态 IP 映射。

## 技术栈

- **GOST**：透明代理，Hash 策略按源 IP 固定分配代理
- **后端**：Python FastAPI + MySQL（asyncmy）
- **前端**：Vue 3 + Element Plus
- **部署**：Docker Compose

## 快速开始

```bash
# 一键启动：GOST + WebUI
./start.sh
```

或分步执行：

```bash
./scripts/start-gost.sh   # 宿主机启动 GOST
./scripts/start-webui.sh  # 或 docker compose up -d
```

访问 http://localhost，默认登录 admin / admin123

## 功能

- **代理池**：Excel/CSV 批量导入，数据持久化
- **PC-代理映射**：添加 PC IP 或网段，查看自动分配的代理，支持手动指定
- **首页**：概览统计与快捷入口

## 部署说明

详见仓库根目录 [部署文档.md](部署文档.md)。数据持久化使用 MySQL，连接串通过环境变量 **`DATABASE_URL`**（`mysql+asyncmy://...`）配置，默认值见 `backend/app/config.py`；可选 `docker compose --profile mysql up -d mysql` 拉起示例库。
