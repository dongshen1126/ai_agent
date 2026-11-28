#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "未找到 .env，已从 .env.example 生成。" >&2
  if [ "${MOCK_LLM:-false}" != "true" ]; then
    echo "请填写 DEEPSEEK_API_KEY（或设置 MOCK_LLM=true）后重新运行。" >&2
    exit 1
  fi
fi

# 优先使用项目内置虚拟环境
if [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
else
  PYTHON="python3"
fi

exec "$PYTHON" -m app.main
