#!/bin/bash
# 停止 GOST 进程
pkill -f "gost -C" 2>/dev/null && echo "GOST 已停止" || echo "GOST 未在运行"
