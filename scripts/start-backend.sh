#!/bin/bash
# 本地启动 Backend（使用 conda 环境 gost-webui）
# 用法: ./scripts/start-backend.sh  默认后台启动并写日志；-f | --foreground 为前台运行
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$PROJECT_DIR/backend"
CONDA_ENV_NAME="gost-webui"
REQUIREMENTS="$BACKEND_DIR/requirements.txt"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/backend.log"
PID_FILE="$LOG_DIR/backend.pid"

DAEMON=true
for arg in "$@"; do
  if [ "$arg" = "-f" ] || [ "$arg" = "--foreground" ]; then
    DAEMON=false
    break
  fi
done

cd "$PROJECT_DIR"
mkdir -p "$LOG_DIR"

if ! command -v conda >/dev/null 2>&1; then
  echo "错误: 未找到 conda，请先安装 Miniconda 或 Anaconda"
  exit 1
fi

# 初始化 conda（供当前 shell 使用）
eval "$(conda shell.bash hook 2>/dev/null)" || true

# 若不存在则创建 conda 环境 gost-webui（Python 3.10）
if ! conda activate "$CONDA_ENV_NAME" 2>/dev/null; then
  echo "未找到 conda 环境 $CONDA_ENV_NAME，正在创建 (Python 3.10)..."
  conda create -n "$CONDA_ENV_NAME" python=3.10 -y
  conda activate "$CONDA_ENV_NAME"
fi
conda activate "$CONDA_ENV_NAME"
echo "使用 conda 环境: $CONDA_ENV_NAME"

# 安装/更新依赖
if [ -f "$REQUIREMENTS" ]; then
  pip install -q -r "$REQUIREMENTS"
fi

# 启动 uvicorn（工作目录为 backend，便于读 config 等）
cd "$BACKEND_DIR"
if [ "$DAEMON" = true ]; then
  nohup python run.py >> "$LOG_FILE" 2>&1 &
  echo $! > "$PID_FILE"
  echo "Backend 已在后台启动 (PID: $(cat "$PID_FILE"))，日志: $LOG_FILE"
  echo "停止: ./scripts/stop-backend.sh 或 kill \$(cat $PID_FILE)"
else
  exec python run.py
fi
