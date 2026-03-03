#!/bin/bash
# 在宿主机启动 GOST（非容器）
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
GOST_CFG="$PROJECT_DIR/gost/gost.yml"
GOST_BIN="${GOST_BIN:-gost}"

cd "$PROJECT_DIR"
echo "当前目录: $PROJECT_DIR"
echo "GOST 配置文件: $GOST_CFG"
echo "GOST 二进制文件: $GOST_BIN"

if [ ! -f "$GOST_CFG" ]; then
  echo "错误: 配置文件不存在 $GOST_CFG"
  exit 1
fi

# 若 gost 不在 PATH，尝试从 GitHub 下载
if ! command -v "$GOST_BIN" &>/dev/null; then
  echo "未找到 gost，尝试下载..."
  ARCH=$(uname -m)
  case "$ARCH" in
    x86_64) GOARCH=amd64 ;;
    aarch64|arm64) GOARCH=arm64 ;;
    *) echo "不支持的架构: $ARCH"; exit 1 ;;
  esac
  OS=$(uname -s | tr '[:upper:]' '[:lower:]')
  [ "$OS" = "darwin" ] && OS="darwin" || OS="linux"
  VERSION="3.2.0"
  URL="https://github.com/go-gost/gost/releases/download/v${VERSION}/gost_${VERSION}_${OS}_${GOARCH}.tar.gz"
  mkdir -p "$PROJECT_DIR/bin"
  echo "下载 GOST: $URL"
  curl -L "$URL" | tar -xz -C "$PROJECT_DIR/bin"
  echo "解压 GOST: $PROJECT_DIR/bin/gost"
  GOST_BIN="$PROJECT_DIR/bin/gost"
  chmod +x "$GOST_BIN"
fi

echo "启动 GOST，配置: $GOST_CFG"
exec "$GOST_BIN" -C "$GOST_CFG"
