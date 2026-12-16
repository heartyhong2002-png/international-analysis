"""Read-only handoff brief & per-role prompt generator from AGENT_SYNC.md.

Usage:
  python scripts/ops/handoff_brief.py --summary
  python scripts/ops/handoff_brief.py --prompt llm
  python scripts/ops/handoff_brief.py --prompt all
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
SYNC_FILE = ROOT / "AGENT_SYNC.md"

ROLES: dict[str, dict[str, object]] = {
    "llm": {
        "session": "세션 3 (LLM 분석·경보 산식)",
        "aliases": ("LLM", "산식", "분석"),
        "scope": "scripts/analysis/*, scripts/validation/verify_model_consensus.py, sample_for_review.py, backtest_tev1.py",
        "forbid": "수집기·DB DDL·대시보드 수정, 유료 API 무단 호출, tev1 단독 공식 Alert, 사람 검수 라벨 덮어쓰기, 산식·임계값 사후 끼워맞추기",
        "verify": "py_compile + tests/test_cross_verified_wiring.py (승격 배선 건드린 경우)",
    },
    "qa": {
        "session": "세션 6 (검증·QA)",
        "aliases": ("검증·QA", "QA"),
        "scope": "data/pending_human_review.csv, data/review_log.csv, data/false_alarm_missed_signal_log.csv, data/validation_backtest_log.csv, docs/current/VALIDATION_PLAN.md",
        "forbid": "기존 라벨 덮어쓰기, Stage 1 마스킹 우회, 게이트 전 성능 주장·t-test/ANOVA, TEST fixture를 운영 성과로 보고",
        "verify": "CSV 컬럼 수 정합 확인 + human_blind_review.py --status (읽기 전용)",
    },
    "db": {
        "session": "세션 4 (DB·증거 저장소)",
        "aliases": ("DB·검증 저장소", "DB·"),
        "scope": "scripts/db/*, tests/test_evidence_*.py, docs/current/DATABASE_SETUP.md, docs/current/EVIDENCE_WRITER_CONTRACT.md",
        "forbid": "UPSERT로 이력 삭제, 운영 DB 임의 쓰기, LLM/대시보드/수집기 본문 수정",
        "verify": "py_compile + tests/test_evidence_contract.py + check_evidence_layer.py (읽기 전용, docker ps 확인)",
    },
    "preprocess": {
        "session": "세션 2-1 (전처리·필터링)",
        "aliases": ("전처리", "preprocessing"),
        "scope": "scripts/automation/preprocess_signals.py, scripts/pipeline/bridge_preprocess_lanes.py, data/automation/*",
        "forbid": "scripts/collection/*, dags/*, DB DDL, 대시보드 UI 수정, Alert Level 산정",
        "verify": "preprocess_signals.py --self-test + bridge_preprocess_lanes.py 재실행",
    },
    "collection": {
        "session": "세션 2 (수집·파이프라인)",
        "aliases": ("수집", "collection"),
        "scope": "scripts/collection/*, scripts/run_pipeline.py 수집 단계, config/source_registry/*",
        "forbid": "비공개/우회 수집, 단일 출처 Alert 격상, 검증 상태 최종 판정",
        "verify": "py_compile + --collect-only / --limit 3 드라이런 (API 키 로그 출력 금지)",
    },
    "dashboard": {
        "session": "세션 5 (대시보드·보고서)",
        "aliases": ("대시보드", "dashboard"),
        "scope": "scripts/dashboard/*, output/dashboard/*",
        "forbid": "Alert Level 뷰 재계산, 기사 수로 Critical 생성, 결측치를 0이나 정상으로 표시",
        "verify": "py_compile + generate_dashboard_v2.py / run_pipeline.py --prototype-refresh 재생성 확인",
    },
    "portfolio": {
        "session": "세션 7 (발표·포트폴리오)",
        "aliases": ("포트폴리오", "portfolio", "발표"),
        "scope": "docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md, docs/current/PORTFOLIO_AND_REPORT_GUIDE.md",
        "forbid": "코드 구현, prof_kang_project/ 혼합, 미완료를 완성처럼 기술",
        "verify": "AGENT_SYNC 최신 수치(Stage 1 0/7, 운영 경보 1건 등)와 표현 일치 확인",
    },
    "prof-kang": {
        "session": "세션 8 (강송희 교수님 트랙)",
        "aliases": ("교수님", "prof_kang", "Professor Kang"),
        "scope": "prof_kang_project/*",
        "forbid": "scripts/·config/·DB·대시보드 코드 수정, 예측 적중 주장, 개인 포트폴리오 성과와 혼합",
        "verify": "feedbacks/ 피드백 → Action Item → README 트래커 정합 확인",
    },
}

COMMON_HEADER = """[공통 규칙]
- 이 프로젝트는 국제정세 예측이 아니라 OSINT 기반 공급망·지정학 리스크 조기경보 시스템이다. "예측/확정" 대신 "위험 신호/경보/근거/확인 필요"를 쓴다.
- 표준 런타임: .venv Python 3.13. 작업 전 `git fetch origin` + `git status -sb`로 tip 확인.
- 개인 포트폴리오와 prof_kang_project/ 트랙 분리. 타 세션 in-progress 파일 비접촉. 무단 커밋·push 금지.
- 완료 후 AGENT_SYNC.md에 한 일 / 바꾼 파일 / 확인한 것 / 다음 작업 / 주의할 점을 5줄 이내로 남긴다."""


def run_git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def parse_handoffs(text: str) -> list[tuple[str, str, str, list[str]]]:
    blocks: list[tuple[str, str, str, list[str]]] = []
    matches = list(re.finditer(r"(?m)^(\d{4}-\d{2}-\d{2}) \[([^\]]+)\]\s*$", text))
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        blocks.append((m.group(1), m.group(2), body, body.splitlines()))
    return blocks


def match_role(title: str, role_key: str) -> bool:
    return any(alias in title for alias in ROLES[role_key]["aliases"])  # type: ignore[attr-defined]


def extract_next_actions(body_lines: list[str], max_lines: int = 8) -> list[str]:
    out: list[str] = []
    capture = False
    for line in body_lines:
        if re.search(r"다음 작업|컨트롤타워 확인 필요|승인 대기", line):
            capture = True
            out.append(line.strip())
            continue
        if capture and re.match(r"^\s{2,}\S", line):
            out.append(line.strip())
            if len(out) >= max_lines:
                break
        elif capture and line.strip():
            break
    return out[:max_lines]


def get_git_context() -> tuple[str, str, list[str]]:
    tip = run_git("log", "-1", "--oneline")
    dirty = [l for l in run_git("status", "--short").splitlines() if l.strip()]
    qwen_unmerged: list[str] = []
    for line in run_git("for-each-ref", "--format=%(refname:short)", "refs/heads/qwen").splitlines():
        b = line.strip()
        if not b:
            continue
        cnt = run_git("rev-list", "--count", f"origin/main..{b}")
        if cnt and cnt != "0":
            qwen_unmerged.append(f"{b} ({cnt}커밋)")
    return tip, "\n".join(dirty), qwen_unmerged


def build_role_prompt(role_key: str, handoffs: list[tuple[str, str, str, list[str]]]) -> str:
    role = ROLES[role_key]
    tip, dirty, qwen_unmerged = get_git_context()
    matched = [(d, t, lines) for d, t, _b, lines in handoffs if match_role(t, role_key)][:2]
    lines = [
        f"너는 {role['session']}이다. 아래 맥락과 최신 handoff를 읽고 후속 작업을 제안하거나, 승인된 범위 안에서만 실행해줘.",
        "",
        COMMON_HEADER,
        "",
        f"[담당 파일 스코프] {role['scope']}",
        f"[절대 금지] {role['forbid']}",
        f"[검증] {role['verify']}",
        "",
        f"[현재 Git 상태] tip: {tip or 'unknown'}",
        f"- 미커밋/untracked: {len(dirty.splitlines()) if dirty else 0}건",
        f"- main 미병합 qwen/* 브랜치: {', '.join(qwen_unmerged) if qwen_unmerged else '없음'}",
        "",
        f"[최신 {role['session']} 관련 handoff]",
    ]
    if not matched:
        lines.append("- 관련 최신 handoff 없음 (AGENT_SYNC.md 확인)")
    for d, title, body_lines in matched:
        lines.append(f"- {d} [{title}]")
        for action in extract_next_actions(body_lines):
            lines.append(f"  {action}")
    lines.append("")
    lines.append("먼저 PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단 보드를 확인하고, 코드를 수정해야 하는 단계면 범위·검증 명령을 먼저 제시해줘.")
    return "\n".join(lines)


def print_summary(handoffs: list[tuple[str, str, str, list[str]]]) -> None:
    tip, dirty, qwen_unmerged = get_git_context()
    print(f"tip: {tip or 'unknown'}")
    print(f"워킹트리 dirty: {len(dirty.splitlines()) if dirty else 0}건")
    print(f"미병합 qwen/*: {', '.join(qwen_unmerged) if qwen_unmerged else '없음'}")
    print("\n[최신 handoff 5건]")
    for d, title, _b, lines in handoffs[:5]:
        actions = extract_next_actions(lines, max_lines=3)
        print(f"- {d} [{title}]")
        for a in actions:
            print(f"    {a}")
    print("\n사용법: python scripts/ops/handoff_brief.py --prompt <llm|qa|db|preprocess|collection|dashboard|portfolio|prof-kang|all>")


def main() -> int:
    parser = argparse.ArgumentParser(description="AGENT_SYNC handoff 요약 및 역할별 인수인계 프롬프트 생성 (읽기 전용)")
    parser.add_argument("--summary", action="store_true", help="git 상태 + 최신 handoff 후속 작업 요약")
    parser.add_argument("--prompt", metavar="ROLE", help="역할별 붙여넣기 프롬프트 출력 (all: 전체)")
    args = parser.parse_args()
    if not SYNC_FILE.exists():
        print("AGENT_SYNC.md not found", file=sys.stderr)
        return 1
    text = SYNC_FILE.read_text(encoding="utf-8")
    handoffs = parse_handoffs(text)
    if args.prompt:
        if args.prompt == "all":
            for key in ROLES:
                print(f"\n{'=' * 72}\n# ROLE: {key}\n{'=' * 72}\n")
                print(build_role_prompt(key, handoffs))
        elif args.prompt in ROLES:
            print(build_role_prompt(args.prompt, handoffs))
        else:
            print(f"Unknown role: {args.prompt} (choose from {', '.join(ROLES)}, all)", file=sys.stderr)
            return 1
    else:
        print_summary(handoffs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
