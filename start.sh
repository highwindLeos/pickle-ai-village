#!/usr/bin/env bash
# 피클 AI 마을 — macOS / Linux 실행 스크립트
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "가상환경이 없어 install.sh 를 먼저 실행합니다..."
  bash ./install.sh
fi

# shellcheck disable=SC1091
source .venv/bin/activate

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

export VILLAGE_OPEN_BROWSER="${VILLAGE_OPEN_BROWSER:-1}"
exec python server.py
