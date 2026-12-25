#!/usr/bin/env bash
# 피클 AI 마을 — macOS / Linux 설치 스크립트
set -e
cd "$(dirname "$0")"

PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "python3 가 필요합니다 (Python 3.10 이상)."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/3] 가상환경(.venv)을 만듭니다..."
  "$PY" -m venv .venv
fi

echo "[2/3] 필요한 패키지를 설치합니다..."
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

if [ ! -f ".env" ]; then
  echo "[3/3] .env 파일을 만듭니다 (.env.example 복사)"
  cp .env.example .env
else
  echo "[3/3] 기존 .env 파일을 그대로 둡니다."
fi

chmod +x start.sh install.sh 2>/dev/null || true
echo
echo "설치 완료! 이제 ./start.sh 를 실행하세요."
