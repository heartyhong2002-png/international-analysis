"""
load_validation_audit.py — 검증 CSV/사람 검수 → alert_validation_audit
======================================================================

원본 CSV는 읽기만 하고 덮어쓰지 않는다. DB에는 append-only로 적재한다.

지원 입력:
  1) data/validation_backtest_log.csv  (VALIDATION_PLAN 스키마)
  2) data/review_log.csv 중 human_label이 채워진 행 (톤 검수 → 잠정 판정 매핑)
  3) data/pending_human_review.csv, data/validation/pending_blind_review_stage1.csv
     중 §10.4.7 완료 조건을 채운 행 (5항목 검수판정 → 확정 판정)
  4) data/false_alarm_missed_signal_log.csv (오류 후보)

TEST fixture 행은 기본 제외(--include-fixtures로만 포함).
§10.4.7에 따라 5항목·reviewer_decision·reviewed_at이 빠진 행은 적재하지 않고
개수만 보고한다(대기열을 운영 성과로 부풀리지 않기 위한 게이트).
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from evidence_writer import (
    ValidationInput,
    append_validation_audits,
    is_test_fixture_issue,
)

_ROOT = Path(__file__).resolve().parents[2]

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DECISION_TO_VERDICT = {
    "accept": "confirmed",
    "revise": "insufficient_evidence",
    "reject": "false_alarm",
    "confirmed": "confirmed",
    "false_alarm": "false_alarm",
    "missed_signal": "missed_signal",
    "insufficient_evidence": "insufficient_evidence",
    "pending_review": "pending_review",
    "pending": "pending_review",
}

# review_log.csv tone labels → provisional validation verdicts (not final alert QA)
HUMAN_LABEL_TO_VERDICT = {
    "critical": "pending_review",
    "negative": "pending_review",
    "neutral": "pending_review",
    "positive": "pending_review",
    "accept": "confirmed",
    "revise": "insufficient_evidence",
    "reject": "false_alarm",
}

ERROR_TYPE_TO_VERDICT = {
    "false_alarm_candidate": "false_alarm",
    "missed_signal_candidate": "missed_signal",
    "evidence_gap": "insufficient_evidence",
}

# VALIDATION_PLAN §10.4.7 완료 조건: 이 항목이 채워진 행만 alert_validation_audit 대상이다.
COMPLETED_DECISIONS = frozenset({"accept", "revise", "reject"})
REQUIRED_REVIEW_FIELDS = (
    "reviewer_decision",
    "evidence_quote_supported",
    "source_quality",
    "interpretation_assessment",
    "error_type",
)


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _map_verdict(raw: str) -> Optional[str]:
    key = (raw or "").strip().lower()
    return DECISION_TO_VERDICT.get(key)


def _normalize_alert_level(raw: str) -> Optional[str]:
    """`고경보(CRITICAL)` 같은 표시 문자열에서 WATCH|WARNING|CRITICAL만 추출한다(VARCHAR(20) 보호)."""
    text = (raw or "").strip().upper()
    if not text:
        return None
    if text in {"WATCH", "WARNING", "CRITICAL"}:
        return text
    m = re.search(r"\b(WATCH|WARNING|CRITICAL)\b", text)
    return m.group(1) if m else None


def from_backtest_log(
    path: Path,
    *,
    include_fixtures: bool = False,
) -> List[ValidationInput]:
    rows = _read_csv(path)
    out: List[ValidationInput] = []
    for r in rows:
        issue = (r.get("issue_id") or r.get("issue_key") or "").strip()
        if not issue:
            continue
        if not include_fixtures and is_test_fixture_issue(issue):
            continue
        decision = (
            r.get("alert_decision")
            or r.get("reviewer_decision")
            or r.get("verdict")
            or ""
        ).strip()
        verdict = _map_verdict(decision)
        if not verdict:
            continue
        reviewed_at = (r.get("reviewed_at") or r.get("reference_date") or "").strip()
        if not reviewed_at:
            continue
        rationale_parts = [
            f"backtest_id={r.get('backtest_id') or ''}",
            f"evidence_support={r.get('evidence_support') or r.get('evidence_quote_supported') or ''}",
            f"source_quality={r.get('source_quality') or ''}",
            f"interpretation={r.get('interpretation_assessment') or ''}",
            f"limitations={r.get('limitations') or ''}",
            f"post_note={r.get('post_reference_note') or r.get('post_event_notes') or ''}",
        ]
        alert_level = _normalize_alert_level(r.get("alert_level") or "")
        out.append(
            ValidationInput(
                issue_key=issue,
                audit_type="frozen_backtest",
                verdict=verdict,
                reviewed_at=reviewed_at,
                rationale="; ".join(p for p in rationale_parts if not p.endswith("=")),
                expected_alert_level=alert_level,
                observed_outcome=(r.get("post_reference_note") or "")[:100] or None,
                validation_window_start=(r.get("observation_start") or None),
                validation_window_end=(r.get("observation_end") or None),
                reviewer=(r.get("reviewer_id") or "backtest_csv") or None,
                evidence_sufficiency=(r.get("evidence_support") or None),
                reference_url=(r.get("evidence_urls") or None),
            )
        )
    return out


def from_review_log(
    path: Path,
    *,
    include_fixtures: bool = False,
) -> List[ValidationInput]:
    """사람 톤 검수 완료 행만 잠정 pending/판정으로 연결. review_log.csv는 수정하지 않음."""
    rows = _read_csv(path)
    out: List[ValidationInput] = []
    for r in rows:
        human = (r.get("human_label") or "").strip()
        if not human:
            continue
        issue_raw = (r.get("issue_ids") or "").strip()
        # issue_ids may be like "['Trump_Economy']" or empty
        issue = issue_raw.strip("[]'\" ")
        if "," in issue:
            issue = issue.split(",")[0].strip("[]'\" ")
        if not issue:
            issue = f"review_article:{(r.get('article_id') or 'unknown')}"
        if not include_fixtures and is_test_fixture_issue(issue):
            continue
        verdict = HUMAN_LABEL_TO_VERDICT.get(human.lower())
        if not verdict:
            verdict = "pending_review"
        reviewed_at = (r.get("reviewed_at") or r.get("collected_at") or "").strip()
        if not reviewed_at:
            continue
        # Normalize timezone-ish strings for MySQL DATETIME
        reviewed_at = reviewed_at.replace("Z", "").split("+")[0]
        rationale = (
            f"source=review_log.csv; article_id={r.get('article_id')}; "
            f"human_label={human}; llm_label={r.get('llm_label')}; "
            f"correction_note={r.get('correction_note') or ''}; "
            f"provisional_tone_review_not_alert_qa=1"
        )
        out.append(
            ValidationInput(
                issue_key=issue,
                audit_type="human_tone_review",
                verdict=verdict,
                reviewed_at=reviewed_at,
                rationale=rationale,
                reviewer="review_log",
                evidence_sufficiency="partial" if r.get("llm_evidence_quote") else "unknown",
                reference_url=(r.get("source_url") or r.get("link") or None),
            )
        )
    return out


def _issue_from_row(row: Dict[str, str]) -> str:
    for field in ("issue_key", "issue_id", "issue_ids", "region", "alert_id"):
        raw = (row.get(field) or "").strip()
        if not raw:
            continue
        issue = raw.strip("[]'\" ")
        if "," in issue:
            issue = issue.split(",")[0].strip("[]'\" ")
        return issue[3:] if issue.startswith("SG-") else issue
    return ""


def _incomplete_reason(row: Dict[str, str], fieldnames: List[str]) -> Optional[str]:
    """§10.4.7: 5항목·판정·시점·Stage1 잠금이 채워졌는지 확인하고 미충족 사유를 돌려준다."""
    decision = (row.get("reviewer_decision") or "").strip().lower()
    if decision not in COMPLETED_DECISIONS:
        return "no_decision"
    missing = [f for f in REQUIRED_REVIEW_FIELDS[1:] if not (row.get(f) or "").strip()]
    if missing:
        return "missing:" + ",".join(missing)
    if not (row.get("reviewed_at") or row.get("analyzed_at") or "").strip():
        return "no_reviewed_at"
    if "stage1_locked" in fieldnames and (row.get("stage1_locked") or "").strip().lower() not in {
        "1",
        "true",
        "yes",
        "y",
    }:
        return "stage1_unlocked"
    return None


def from_pending_review(
    path: Path,
    *,
    include_fixtures: bool = False,
) -> Tuple[List[ValidationInput], Dict[str, int]]:
    """사람 5항목 검수 시트 → 완료 행만 확정 판정으로 append. 원본 CSV는 읽기만 한다."""
    rows = _read_csv(path)
    if not rows:
        return [], {"total": 0, "loaded": 0, "incomplete": 0, "fixture": 0}
    fieldnames = list(rows[0].keys())
    out: List[ValidationInput] = []
    incomplete = fixture_skipped = 0
    for i, r in enumerate(rows):
        issue = _issue_from_row(r)
        if not issue:
            incomplete += 1
            continue
        if not include_fixtures and is_test_fixture_issue(issue):
            fixture_skipped += 1
            continue
        reason = _incomplete_reason(r, fieldnames)
        if reason:
            incomplete += 1
            continue
        decision = (r.get("reviewer_decision") or "").strip().lower()
        verdict = DECISION_TO_VERDICT.get(decision, "pending_review")
        reviewed_at = (r.get("reviewed_at") or "").strip()
        reviewed_from = "reviewed_at"
        if not reviewed_at:
            reviewed_at = (r.get("analyzed_at") or "").strip()
            reviewed_from = "analyzed_at"
        reviewed_at = reviewed_at.replace("Z", "").split("+")[0]
        alert_level = _normalize_alert_level(r.get("formula_alert_en") or r.get("alert_level") or "")
        stage1 = (r.get("stage1_locked") or "not_tracked").strip() or "not_tracked"
        row_id = (r.get("article_id") or r.get("alert_id") or f"row{i + 2}").strip()
        rationale = "; ".join(
            f"{k}={r.get(k)}"
            for k in (
                "review_batch_id",
                "review_scope",
                "error_type",
                "error_detail",
                "domain_review_needed",
                "follow_up_date",
            )
            if (r.get(k) or "").strip()
        )
        out.append(
            ValidationInput(
                issue_key=issue,
                audit_type="human_review",
                verdict=verdict,
                reviewed_at=reviewed_at,
                rationale=(
                    f"source={path.name}; row_id={row_id}; reviewed_at_from={reviewed_from}; "
                    f"stage1_locked={stage1}; reviewer_decision={decision}; {rationale}"
                ).strip("; "),
                expected_alert_level=alert_level,
                reviewer=(r.get("reviewer_id") or "human_review_sheet").strip() or "human_review_sheet",
                evidence_sufficiency=(r.get("evidence_quote_supported") or "").strip() or None,
                reference_url=(r.get("evidence_url") or r.get("link") or "").strip() or None,
                source_key=f"human_review:{path.stem}:{row_id}:{decision}",
            )
        )
    return out, {
        "total": len(rows),
        "loaded": len(out),
        "incomplete": incomplete,
        "fixture": fixture_skipped,
    }


def from_error_log(
    path: Path,
    *,
    include_fixtures: bool = False,
) -> List[ValidationInput]:
    rows = _read_csv(path)
    out: List[ValidationInput] = []
    for r in rows:
        issue = (r.get("issue_id") or r.get("issue_key") or "").strip()
        if not issue:
            continue
        if not include_fixtures and is_test_fixture_issue(issue):
            continue
        rtype = (r.get("record_type") or r.get("error_type") or "").strip().lower()
        verdict = ERROR_TYPE_TO_VERDICT.get(rtype)
        if not verdict:
            continue
        reviewed_at = (r.get("discovered_at") or r.get("recheck_date") or "").strip()
        if not reviewed_at:
            continue
        raw_level = (r.get("alert_level_at_time") or "").strip()
        rationale = (
            f"source=false_alarm_missed_signal_log.csv; record_id={r.get('record_id')}; "
            f"why_flagged={r.get('why_flagged')}; hypothesis={r.get('root_cause_hypothesis')}; "
            f"status={r.get('status')}; notes={r.get('notes')}"
        )
        if raw_level:
            rationale += f"; alert_level_at_time={raw_level}"
        out.append(
            ValidationInput(
                issue_key=issue,
                audit_type="error_candidate",
                verdict=verdict,
                reviewed_at=reviewed_at,
                rationale=rationale,
                expected_alert_level=_normalize_alert_level(raw_level),
                observed_outcome=(r.get("status") or None),
                validation_window_start=(r.get("observation_start") or None),
                validation_window_end=(r.get("observation_end") or None),
                reviewer=(r.get("owner") or "error_log"),
                reference_url=(r.get("available_evidence_urls") or None),
            )
        )
    return out


def collect_rows(
    *,
    backtest_path: Path,
    review_path: Path,
    pending_paths: Iterable[Path],
    error_path: Path,
    sources: Iterable[str],
    include_fixtures: bool,
) -> Tuple[List[ValidationInput], List[Dict[str, Any]]]:
    rows: List[ValidationInput] = []
    report: List[Dict[str, Any]] = []
    src = set(sources)

    def _add(name: str, mapped: List[ValidationInput], path: Path, **extra: Any) -> None:
        rows.extend(mapped)
        report.append(
            {
                "source": name,
                "path": str(path),
                "exists": path.exists(),
                "mapped": len(mapped),
                **extra,
            }
        )

    if "backtest" in src:
        _add(
            "backtest",
            from_backtest_log(backtest_path, include_fixtures=include_fixtures),
            backtest_path,
        )
    if "review" in src:
        _add(
            "review",
            from_review_log(review_path, include_fixtures=include_fixtures),
            review_path,
        )
    if "pending" in src:
        for path in pending_paths:
            mapped, stat = from_pending_review(path, include_fixtures=include_fixtures)
            _add("pending", mapped, path, **stat)
    if "error" in src:
        _add(
            "error",
            from_error_log(error_path, include_fixtures=include_fixtures),
            error_path,
        )
    return rows, report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Append validation CSVs into alert_validation_audit")
    parser.add_argument(
        "--sources",
        default="backtest,review,pending,error",
        help="Comma list: backtest,review,pending,error",
    )
    parser.add_argument("--backtest-csv", default=str(_ROOT / "data" / "validation_backtest_log.csv"))
    parser.add_argument("--review-csv", default=str(_ROOT / "data" / "review_log.csv"))
    parser.add_argument(
        "--pending-csv", default=str(_ROOT / "data" / "pending_human_review.csv")
    )
    parser.add_argument(
        "--blind-review-csv",
        default=str(_ROOT / "data" / "validation" / "pending_blind_review_stage1.csv"),
    )
    parser.add_argument(
        "--error-csv",
        default=str(_ROOT / "data" / "false_alarm_missed_signal_log.csv"),
    )
    parser.add_argument("--include-fixtures", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-empty", action="store_true")
    parser.add_argument(
        "--backend",
        choices=["postgres", "mysql"],
        default=None,
        help="대상 백엔드 (기본: .env의 DB_BACKEND)",
    )
    args = parser.parse_args(argv)

    if args.backend:
        os.environ["DB_BACKEND"] = args.backend

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    rows, report = collect_rows(
        backtest_path=Path(args.backtest_csv),
        review_path=Path(args.review_csv),
        pending_paths=[Path(args.pending_csv), Path(args.blind_review_csv)],
        error_path=Path(args.error_csv),
        sources=sources,
        include_fixtures=args.include_fixtures,
    )
    for line in report:
        if not line["exists"]:
            print(f"  [{line['source']}] MISSING {line['path']}")
        elif line["source"] == "pending":
            print(
                f"  [{line['source']}] {line['path']} rows={line['total']} "
                f"완료={line['loaded']} §10.4.7_미충족={line['incomplete']} fixture={line['fixture']}"
            )
        else:
            print(f"  [{line['source']}] {line['path']} mapped={line['mapped']}")
    print(f"mapped_rows={len(rows)} sources={sources} dry_run={args.dry_run}")
    if not rows and not args.allow_empty:
        print("No rows to load (CSV 비었거나 §10.4.7 완료 조건 미충족). Nothing written.")
        return 0

    result = append_validation_audits(rows, dry_run=args.dry_run, skip_duplicates=True)
    print(
        f"backend={result['backend']} inserted={result['inserted']} "
        f"skipped_duplicates={result['skipped_duplicates']} "
        f"unlinked_to_alert={result['rows_without_alert_link']} idempotency={result['idempotency']} "
        f"dry_run={result['dry_run']}"
    )
    print("NOTE: source CSV files were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
