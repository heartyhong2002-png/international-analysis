#!/bin/bash
# sync_hermes_edge.sh — S20 Ultra Hermes Agent 설정 자동 동기화 및 적용 스크립트
# (.env 비밀키는 건드리지 않고, Git 저장소의 config.yaml만 안전하게 반영합니다.)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
HERMES_HOME="${HOME}/.hermes"

echo "[1/3] Git 저장소 최신 설정 가져오는 중..."
cd "$REPO_ROOT"
git pull --ff-only origin cursor/actions-light-collection || git pull origin cursor/actions-light-collection || true

echo "[2/3] config.yaml 반영 중 (.env는 보존됨)..."
mkdir -p "$HERMES_HOME"
cp "$REPO_ROOT/config/hermes_edge/config.yaml" "$HERMES_HOME/config.yaml"

echo "[3/3] 적용 완료 확인:"
grep -E "default:|model:" "$HERMES_HOME/config.yaml" | head -n 6
echo "✅ 설정 동기화 완료! 새 모델을 완전히 적용하려면 게이트웨이를 재시작하세요."
