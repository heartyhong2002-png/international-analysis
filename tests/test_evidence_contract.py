"""
evidence_writer 입력 계약 회귀 테스트
=====================================

DB 접속 없이 도는 자기점검용 스크립트다 (pytest 미사용, 기존 tests/ 규칙과 동일).

    python tests/test_evidence_contract.py

대상 계약: docs/current/EVIDENCE_WRITER_CONTRACT.md (evidence-contract-v1)
"""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts" / "db"))

from evidence_writer import (  # noqa: E402
    RUN_KEY_MAX_LEN,
    AlertInput,
    EvidenceInput,
    EvidenceWriteError,
    RiskScoreInput,
    ScoringRunPayload,
    ValidationInput,
    alert_ref_key,
    derive_validation_source_key,
    payload_from_dict,
    sample_payload,
    validate_payload,
)
from load_validation_audit import _incomplete_reason, from_error_log, from_pending_review  # noqa: E402

FAILURES: list[str] = []


def check(label: str, condition: bool) -> None:
    print(f"  {'PASS' if condition else 'FAIL'}  {label}")
    if not condition:
        FAILURES.append(label)


def expect_error(label: str, fn) -> None:
    try:
        fn()
    except EvidenceWriteError as exc:
        check(f"{label} → 거부({str(exc)[:48]}…)", True)
    except Exception as exc:  # 다른 종류면 실패
        check(f"{label} → 예상과 다른 예외 {type(exc).__name__}: {exc}", False)
    else:
        check(f"{label} → 통과하면 안 됨", False)


def base_payload(**over) -> ScoringRunPayload:
    payload = payload_from_dict(sample_payload())
    for key, value in over.items():
        setattr(payload, key, value)
    return payload


def alert_with(urls: list[str], level: str = "CRITICAL", quotes: list[str] | None = None) -> AlertInput:
    quotes = quotes if quotes is not None else ["quote"] * len(urls)
    return AlertInput(
        issue_key="Middle_East",
        event_type="raised",
        alert_level=level,
        triggered_at="2026-11-23T09:00:00",
        decision_rationale="산식 결과 매핑",
        evidence=[
            EvidenceInput(source_url=u, evidence_quote=q)
            for u, q in zip(urls, quotes)
        ],
    )


def test_sample_and_fixture() -> None:
    print("\n[1] 샘플 payload와 TEST fixture는 계약을 만족해야 한다")
    try:
        validate_payload(base_payload())
        check("sample_payload() validate 통과", True)
    except Exception as exc:
        check(f"sample_payload() validate 통과 ({exc})", False)

    from manage_test_fixtures import build_fixture_payload

    try:
        validate_payload(build_fixture_payload())
        check("build_fixture_payload() validate 통과", True)
    except Exception as exc:
        check(f"build_fixture_payload() validate 통과 ({exc})", False)


def test_run_key_and_hash() -> None:
    print("\n[2] run_key·config_hash 형식 (CHAR(36)/CHAR(64) 잘림 방지)")
    expect_error(
        f"run_key {RUN_KEY_MAX_LEN + 1}자",
        lambda: validate_payload(base_payload(run_key="R" * (RUN_KEY_MAX_LEN + 1))),
    )
    expect_error(
        "config_hash에 sha256: 접두사",
        lambda: validate_payload(base_payload(config_hash="sha256:" + "0" * 64)),
    )
    try:
        validate_payload(base_payload(config_hash="a" * 64))
        check("bare 64-hex config_hash 통과", True)
    except Exception as exc:
        check(f"bare 64-hex config_hash 통과 ({exc})", False)
    expect_error(
        "빈 run_key",
        lambda: validate_payload(base_payload(run_key="  ")),
    )


def test_evidence_rules() -> None:
    print("\n[3] 근거 규칙 (VALIDATION_PLAN §5: URL+인용, 단일 출처 CRITICAL 금지)")
    payload = base_payload()
    # 경보 객체를 매번 교체하므로 local_key를 참조하는 검수 행은 비운다 (근거 규칙만 본다).
    payload.validations = []
    payload.alerts = [alert_with(["https://a.invalid/1"])]
    expect_error("단일 출처 CRITICAL", lambda: validate_payload(payload))

    payload.alerts = [alert_with(["https://a.invalid/1", "https://b.invalid/2"])]
    try:
        validate_payload(payload)
        check("2개 출처 CRITICAL 통과", True)
    except Exception as exc:
        check(f"2개 출처 CRITICAL 통과 ({exc})", False)

    payload.alerts = [alert_with(["https://a.invalid/1"], level="WATCH")]
    try:
        validate_payload(payload)
        check("단일 출처 WATCH 통과 (Warning 미만은 허용)", True)
    except Exception as exc:
        check(f"단일 출처 WATCH 통과 ({exc})", False)

    payload.alerts = [alert_with([None], quotes=["quote"])]
    expect_error("source_url 없는 경보", lambda: validate_payload(payload))

    payload.alerts = [alert_with(["https://a.invalid/1"], quotes=[None])]
    expect_error("evidence_quote 없는 경보", lambda: validate_payload(payload))

    payload.alerts = [
        AlertInput(
            issue_key="Middle_East",
            event_type="raised",
            alert_level="WARNING",
            triggered_at="2026-11-23T09:00:00",
            decision_rationale="근거 0건",
        )
    ]
    expect_error("evidence 배열 자체가 빈 경보", lambda: validate_payload(payload))


def test_local_key_linking() -> None:
    print("\n[4] 같은 이슈 복수 이벤트에서 판정 연결 (local_key)")
    payload = base_payload()
    raised = AlertInput(
        issue_key="Middle_East",
        local_key="me-raised",
        event_type="raised",
        alert_level="WATCH",
        triggered_at="2026-11-23T09:00:00",
        decision_rationale="1차",
        evidence=[EvidenceInput(source_url="https://a.invalid/1", evidence_quote="q1")],
    )
    changed = AlertInput(
        issue_key="Middle_East",
        local_key="me-changed",
        event_type="level_changed",
        alert_level="WARNING",
        previous_alert_level="WATCH",
        triggered_at="2026-11-23T12:00:00",
        decision_rationale="2차",
        evidence=[EvidenceInput(source_url="https://a.invalid/2", evidence_quote="q2")],
    )
    payload.alerts = [raised, changed]
    payload.validations = [
        ValidationInput(
            issue_key="Middle_East",
            audit_type="human_review",
            verdict="false_alarm",
            reviewed_at="2026-11-23T13:00:00",
            rationale="1차 경보만 기각",
            alert_local_key="me-raised",
        )
    ]
    try:
        validate_payload(payload)
        check("복수 이벤트 + alert_local_key validate 통과", True)
    except Exception as exc:
        check(f"복수 이벤트 + alert_local_key validate 통과 ({exc})", False)
    check(
        "alert_ref_key가 issue_key 대신 local_key를 쓴다",
        alert_ref_key(raised) == "me-raised" and alert_ref_key(changed) == "me-changed",
    )
    payload.validations[0].alert_local_key = "missing-key"
    expect_error("존재하지 않는 alert_local_key", lambda: validate_payload(payload))


def test_source_key_idempotency() -> None:
    print("\n[5] 검수 판정 멱등 키 (같은 행 재적재 방지)")
    v = ValidationInput(
        issue_key="Middle_East",
        audit_type="human_review",
        verdict="confirmed",
        reviewed_at="2026-11-23T13:00:00",
        rationale="5항목 검수 완료",
        reviewer="r1",
    )
    again = ValidationInput(**{**v.__dict__})
    check("파생 source_key 결정론적", derive_validation_source_key(v) == derive_validation_source_key(again))
    check(
        "파생 source_key는 64-hex",
        len(derive_validation_source_key(v)) == 64
        and all(c in "0123456789abcdef" for c in derive_validation_source_key(v)),
    )
    explicit = ValidationInput(**{**v.__dict__, "source_key": "human_review:bt-1:accept"})
    check("명시 source_key 그대로 사용", derive_validation_source_key(explicit) == "human_review:bt-1:accept")
    payload = base_payload()
    payload.validations = [v, again]
    expect_error("payload 안 중복 source_key", lambda: validate_payload(payload))


def test_unknown_field() -> None:
    print("\n[6] 오타 필드는 조용히 버려지지 않는다")
    data = sample_payload()
    data["scores"][0]["normalised_score"] = 0.5  # 흔한 철자 오타
    expect_error("unknown field", lambda: payload_from_dict(data))


def test_pending_review_gate() -> None:
    print("\n[7] §10.4.7 사람 검수 완료 게이트")
    complete = {
        "article_id": "A-1",
        "issue_ids": "['Middle_East']",
        "reviewer_decision": "accept",
        "evidence_quote_supported": "supported",
        "source_quality": "primary",
        "interpretation_assessment": "supported",
        "error_type": "none",
        "reviewed_at": "2026-11-22T10:00:00",
        "stage1_locked": "true",
    }
    fields = list(complete.keys())
    check("5항목 완료 행은 적재 대상", _incomplete_reason(complete, fields) is None)
    check("판정 미기재는 제외", _incomplete_reason({**complete, "reviewer_decision": ""}, fields) == "no_decision")
    check(
        "해석수위 누락은 제외",
        (_incomplete_reason({**complete, "interpretation_assessment": ""}, fields) or "").startswith("missing:"),
    )
    check(
        "Stage1 미잠금은 제외",
        _incomplete_reason({**complete, "stage1_locked": "false"}, fields) == "stage1_unlocked",
    )
    check(
        "컬럼 자체가 없으면 stage1 잠금 검사를 건너뛴다",
        _incomplete_reason(
            {k: v for k, v in complete.items() if k != "stage1_locked"},
            [f for f in fields if f != "stage1_locked"],
        )
        is None,
    )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pending_human_review.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerow(complete)
            writer.writerow({**complete, "article_id": "A-2", "reviewer_decision": ""})
            writer.writerow({**complete, "article_id": "A-3", "issue_ids": "['TEST_FAKE']"})
            writer.writerow(
                {**complete, "article_id": "A-4", "reviewer_decision": "reject", "reviewed_at": ""}
            )
        rows, stats = from_pending_review(path)
        check("완료 1건·미충족 2건·fixture 1건", stats == {"total": 4, "loaded": 1, "incomplete": 2, "fixture": 1})
        check("accept → confirmed", rows and rows[0].verdict == "confirmed")
        check("audit_type=human_review", rows and rows[0].audit_type == "human_review")
        check(
            "source_key에 행 ID 포함",
            rows and rows[0].source_key == "human_review:pending_human_review:A-1:accept",
        )
        check(
            "rationale에 stage1_locked 기록",
            rows and "stage1_locked=true" in rows[0].rationale,
        )
        rows2, stats2 = from_pending_review(path, include_fixtures=True)
        check("--include-fixtures에서도 fixture 이슈는 별도 집계", stats2["fixture"] == 0 and len(rows2) == 2)


def test_error_log_alert_level_normalization() -> None:
    print("\n[8] 오탐/미탐 로더 expected_alert_level 정규화 (VARCHAR(20) 초과 방지)")
    fields = [
        "record_id", "record_type", "issue_id", "discovered_at", "alert_level_at_time",
        "why_flagged", "root_cause_hypothesis", "status", "owner", "notes",
    ]
    base = {
        "discovered_at": "2026-12-14",
        "why_flagged": "test",
        "root_cause_hypothesis": "test",
        "status": "open",
        "owner": "qa",
        "notes": "",
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "false_alarm_missed_signal_log.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerow({**base, "record_id": "V-1", "record_type": "evidence_gap", "issue_id": "red_sea_shipping", "alert_level_at_time": "확인 필요(INSUFFICIENT_EVIDENCE)"})
            writer.writerow({**base, "record_id": "V-2", "record_type": "false_alarm_candidate", "issue_id": "russia_sanctions_energy", "alert_level_at_time": "고경보(CRITICAL)"})
        rows = from_error_log(path)
        check("오탐/미탐 로그 2건 매핑", len(rows) == 2)
        check(
            "INSUFFICIENT_EVIDENCE 표시는 None으로 정규화되고 원문은 rationale에 보존",
            rows[0].expected_alert_level is None and "확인 필요(INSUFFICIENT_EVIDENCE)" in rows[0].rationale,
        )
        check("고경보(CRITICAL) → CRITICAL", rows[1].expected_alert_level == "CRITICAL")


def main() -> int:
    print("=" * 68)
    print("evidence-contract-v1 회귀 테스트 (DB 접속 없음)")
    print("=" * 68)
    test_sample_and_fixture()
    test_run_key_and_hash()
    test_evidence_rules()
    test_local_key_linking()
    test_source_key_idempotency()
    test_unknown_field()
    test_pending_review_gate()
    test_error_log_alert_level_normalization()
    print("\n" + "=" * 68)
    if FAILURES:
        print(f"FAILED {len(FAILURES)}건")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
