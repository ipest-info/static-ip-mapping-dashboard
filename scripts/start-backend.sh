#!/bin/bash
# 本地启动 Backend（使用 venv 或 conda）
# 用法: ./scripts/start-backend.sh [ -d | --daemon ]  不加参数为前台运行，-d 为后台
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$PROJECT_DIR/backend"
VENV_DIR="$PROJECT_DIR/venv"
VENV_DIR_ALT="$PROJECT_DIR/.venv"
REQUIREMENTS="$BACKEND_DIR/requirements.txt"
LOG_DIR="$PROJECT_DIR/logs"
PID_FILE="$PROJECT_DIR/logs/backend.pid"

DAEMON=false
for arg in "$@"; do
  [ "$arg" = "-d" ] || [ "$arg" = "--daemon" ] && DAEMON=true && break
done

cd "$PROJECT_DIR"
mkdir -p "$LOG_DIR"

# 选择并激活 Python 环境：优先 conda（CONDA_ENV），否则 venv
activate_script=""
if [ -n "$CONDA_ENV" ]; then
  if command -v conda >/dev/null 2>&1; then
    eval "$(conda shell.bash hook 2>/dev/null)" || true
    if conda activate "$CONDA_ENV" 2>/dev/null; then
      echo "使用 conda 环境: $CONDA_ENV"
    else
      echo "未找到 conda 环境 $CONDA_ENV，尝试 venv"
      CONDA_ENV=""
    fi
  else
    echo "已设置 CONDA_ENV 但未找到 conda，尝试 venv"
    CONDA_ENV=""
  fi
fi

if [ -z "$CONDA_ENV" ]; then
  for v in "$VENV_DIR_ALT" "$VENV_DIR"; do
    if [ -d "$v" ] && [ -f "$v/bin/activate" ]; then
      activate_script="$v/bin/activate"
      break
    fi
  done
  if [ -z "$activate_script" ]; then
    echo "未找到 venv，正在创建 $VENV_DIR ..."
    python3 -m venv "$VENV_DIR"
    activate_script="$VENV_DIR/bin/activate"
  fi
  echo "使用 venv: $activate_script"
  # shellcheck source=/dev/null
  source "$activate_script"
fi

# 安装/更新依赖
if [ -f "$REQUIREMENTS" ]; then
  pip install -q -r "$REQUIREMENTS"
fi

# 启动 uvicorn（工作目录为 backend，便于读 config 等）
cd "$BACKEND_DIR"
if [ "$DAEMON" = true ]; then
  nohup python run.py >> "$LOG_DIR/backend.log" 2>&1 &
  echo $! > "$PID_FILE"
  echo "Backend 已在后台启动 (PID: $(cat "$PID_FILE"))，日志: $LOG_DIR/backend.log"
  echo "停止: ./scripts/stop-backend.sh 或 kill \$(cat $PID_FILE)"
else
  exec python run.py
fi
