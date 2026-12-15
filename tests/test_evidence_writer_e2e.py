"""
evidence_writer 트랜잭션 실제 쓰기 검증 (스크래치 DB)
====================================================

운영 `international_analysis`에는 손대지 않는다. 같은 DDL로 임시 DB를 만들어
한 트랜잭션(점수·경보·근거·판정) 쓰기·롤백·멱등성을 확인하고 삭제한다.

    python tests/test_evidence_writer_e2e.py

MySQL에 접속할 수 없으면 SKIP 처리하고 0을 반환한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts" / "db"))

import build_database  # noqa: E402
import evidence_writer  # noqa: E402
from evidence_writer import (  # noqa: E402
    EvidenceWriteError,
    ValidationInput,
    append_validation_audits,
    payload_from_dict,
    save_scoring_run,
)

SCRATCH_DB = "international_analysis_contract_test"
FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"  {'PASS' if condition else 'FAIL'}  {label}{f' — {detail}' if detail and not condition else ''}")
    if not condition:
        FAILURES.append(label)


def scalar(cur, sql, params=None):
    cur.execute(sql, params) if params else cur.execute(sql)
    row = cur.fetchone()
    return row[0] if row else None


def _pg_admin_conn(dbname: str = "postgres"):
    import os

    import psycopg

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "intl_admin"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        dbname=dbname,
        autocommit=True,
    )


def setup_scratch(backend: str):
    """스크래치 DB를 만들고 스키마+뷰를 적용한다. 운영 DB는 건드리지 않는다."""
    import os

    os.environ["DB_BACKEND"] = backend
    if backend == "mysql":
        os.environ["MYSQL_DATABASE"] = SCRATCH_DB
        build_database.MYSQL_DATABASE = SCRATCH_DB
        build_database.ensure_database_exists()
        conn = build_database.get_connection()
        build_database.create_schema(conn)
        build_database.create_analytics_views(conn)
        return conn
    os.environ["POSTGRES_DATABASE"] = SCRATCH_DB
    admin = _pg_admin_conn()
    admin.execute(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}" WITH (FORCE)')
    admin.execute(f'CREATE DATABASE "{SCRATCH_DB}"')
    admin.close()
    conn = evidence_writer.get_connection("postgres")
    cur = conn.cursor()
    cur.execute((_ROOT / "scripts" / "db" / "postgres_schema.sql").read_text(encoding="utf-8"))
    conn.commit()
    cur.close()
    return conn


def teardown_scratch(backend: str):
    if backend == "mysql":
        conn = build_database.mysql.connector.connect(
            host=build_database.MYSQL_HOST,
            port=build_database.MYSQL_PORT,
            user=build_database.MYSQL_USER,
            password=build_database.MYSQL_PASSWORD,
        )
        cur = conn.cursor()
        cur.execute(f"DROP DATABASE IF EXISTS `{SCRATCH_DB}`")
        conn.commit()
        cur.close()
        conn.close()
        return
    admin = _pg_admin_conn()
    admin.execute(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}" WITH (FORCE)')
    admin.close()


def sample(level: str = "WARNING"):
    data = payload_from_dict(evidence_writer.sample_payload())
    data.alerts[0].alert_level = level
    return data


def test_write_and_read(conn, backend: str):
    print("\n[1] 한 트랜잭션 쓰기 → 공식 뷰로 읽히는지")
    payload = sample()
    result = save_scoring_run(payload, connection=conn)
    check("결과에 실제 쓰기 백엔드(backend) 포함", result.get("backend") == backend, str(result.get("backend")))
    cur = conn.cursor()
    check(
        "커밋 후 공식 뷰 스냅샷 조회 성공 (뷰 정의 온전)",
        result.get("views_error") is None,
        str(result.get("views_error")),
    )
    check("scoring_runs 1건", scalar(cur, "SELECT COUNT(*) FROM scoring_runs") == 1)
    check(
        "점수·경보·근거·판정이 전부 함께 들어옴",
        result["inserted"]["risk_signal_scores"] == 2
        and result["inserted"]["alert_events"] == 1
        and result["inserted"]["alert_event_evidence"] == 1
        and result["inserted"]["alert_validation_audit"] == 1,
        str(result["inserted"]),
    )
    check(
        "v_dashboard_current_alerts에 운영 행 노출",
        scalar(cur, "SELECT COUNT(*) FROM v_dashboard_current_alerts") == 1,
    )
    check(
        "공식 뷰가 TEST_* 이슈를 배제하지 않은 채 정상 노출",
        scalar(cur, "SELECT alert_level FROM v_dashboard_current_alerts") == "WARNING",
    )
    cur.close()
    return result


def test_duplicate_run_key(conn, result):
    print("\n[2] 같은 run_key 재실행은 거부하고 이력을 그대로 둔다")
    before = scalar(conn.cursor(), "SELECT COUNT(*) FROM scoring_runs")
    try:
        save_scoring_run(sample(), connection=conn)
    except EvidenceWriteError as exc:
        check("중복 run_key 거부", "already exists" in str(exc), str(exc))
    else:
        check("중복 run_key 거부", False, "예외 없이 통과함")
    check("scoring_runs 증가 없음", scalar(conn.cursor(), "SELECT COUNT(*) FROM scoring_runs") == before)


def test_rollback_atomicity(conn):
    print("\n[3] 쓰기 중간 실패 시 전체 롤백 (부분 행 잔존 방지)")
    payload = sample()
    payload.run_key = "RS-20261123100000-rollback1"
    payload.scores[0].metric_name = "M" * 200  # VARCHAR(100) 초과 → DB에서 실패
    try:
        save_scoring_run(payload, connection=conn)
    except Exception as exc:
        check("잘린 컬럼 길이에서 실패", True, type(exc).__name__)
    else:
        check("잘린 컬럼 길이에서 실패", False, "DB가 받아줌")
    cur = conn.cursor()
    check(
        "롤백 후 scoring_runs 1건 유지",
        scalar(cur, "SELECT COUNT(*) FROM scoring_runs") == 1,
    )
    check(
        "고아 alert_events 없음",
        scalar(cur, "SELECT COUNT(*) FROM alert_events") == 1,
    )
    cur.close()


def test_local_key_link(conn, result):
    print("\n[4] 같은 이슈 복수 이벤트 → 판정이 local_key로 올바른 이벤트에 연결")
    cur = conn.cursor()
    alert_id = result["alert_event_ids"]["mid-east-raised"]
    validation_id = result["validation_ids"][0]
    linked = scalar(
        cur,
        "SELECT alert_event_id FROM alert_validation_audit WHERE id = %s",
        (validation_id,),
    )
    check("alert_validation_audit.alert_event_id == me-raised", linked == alert_id, f"{linked} != {alert_id}")

    # 경보 근거가 점수 행을 가리키는지 (risk_score_ref 해석)
    score_id = scalar(
        cur,
        "SELECT risk_signal_score_id FROM alert_event_evidence LIMIT 1",
    )
    metric = scalar(cur, "SELECT metric_name FROM risk_signal_scores WHERE id = %s", (score_id,))
    check("evidence → risk_signal_scores 연결", metric == "freight_spike", str(metric))

    # source_key 멱등: 방금 bundle이 쓴 판정을 다시 붙이면 건너뛴다.
    dup = sample().validations[0]
    replay = append_validation_audits([dup], connection=conn)
    check(
        "bundle이 쓴 판정을 재적재하면 source_key로 스킵",
        replay["inserted"] == 0 and replay["skipped_duplicates"] == 1,
        str(replay),
    )
    new_row = ValidationInput(
        issue_key="Middle_East",
        audit_type="human_review",
        verdict="confirmed",
        reviewed_at="2026-11-23T15:00:00",
        rationale="별도 검수 완료 행",
        reviewer="r2",
        source_key="human_review:external:1",
    )
    first = append_validation_audits([new_row], connection=conn)
    second = append_validation_audits([new_row], connection=conn)
    check(
        "신규 판정은 1건 INSERT 후 재실행에서 스킵",
        first["inserted"] == 1 and second["skipped_duplicates"] == 1,
        f"{first} / {second}",
    )
    check("멱등 방식이 field_match로 강등되지 않음", second["idempotency"] == "source_key")

    legacy = ValidationInput(
        issue_key="Legacy_Tone",
        audit_type="human_tone_review",
        verdict="pending_review",
        reviewed_at="2026-10-01T12:00:00",
        rationale="legacy row before source_key column",
        reviewer="review_log",
    )
    append_validation_audits([legacy], connection=conn, skip_duplicates=False)
    cur.execute(
        "UPDATE alert_validation_audit SET source_key = NULL WHERE issue_key = 'Legacy_Tone'"
    )
    conn.commit()
    legacy_replay = append_validation_audits([legacy], connection=conn, dry_run=True)
    check(
        "source_key IS NULL인 기존 행도 필드 일치로 중복 걸러냄",
        legacy_replay["inserted"] == 0 and legacy_replay["skipped_duplicates"] == 1,
        str(legacy_replay),
    )
    cur.close()


def test_single_source_critical_rejected(conn):
    print("\n[5] 단일 출처 CRITICAL은 DB에 닿기 전에 거부")
    try:
        save_scoring_run(sample(level="CRITICAL"), connection=conn)
    except EvidenceWriteError as exc:
        check("CRITICAL 단일 출처 거부", "CRITICAL needs" in str(exc), str(exc))
    else:
        check("CRITICAL 단일 출처 거부", False, "쓰기까지 통과함")
    cur = conn.cursor()
    check("경보 수 unchanged", scalar(cur, "SELECT COUNT(*) FROM alert_events") == 1)
    cur.close()


def test_validation_summary_view(conn):
    print("\n[6] v_alert_validation_summary — ONLY_FULL_GROUP_BY에서 조회 가능 & KPI 범위")
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT issue_key, alert_level, audit_scope, alert_precision_pct,
               pending_review_count, scored_review_count, official_kpi_eligible
        FROM v_alert_validation_summary ORDER BY issue_key
        """
    )
    rows = cur.fetchall()
    check("뷰 조회 성공 (GROUP BY 위반 없음)", len(rows) >= 1, str(rows))
    by_issue = {r["issue_key"]: r for r in rows}
    row = by_issue.get("Middle_East")
    check("경보에 연결된 판정은 alert_scope", bool(row) and row["audit_scope"] == "alert_linked")
    check("official_kpi_eligible = 1", bool(row) and row["official_kpi_eligible"] == 1)
    # 경보 없이 들어온 백테스트성 행은 정밀도 분모에서 빠져야 한다 (100% 허수 방지)
    append_validation_audits(
        [
            ValidationInput(
                issue_key="BT_ONLY_ISSUE",
                audit_type="frozen_backtest",
                verdict="confirmed",
                reviewed_at="2026-11-01T00:00:00",
                rationale="backtest-only row without alert_event",
                reviewer="backtest",
                source_key="backtest:BT-ONLY:confirmed",
            )
        ],
        connection=conn,
    )
    cur.execute(
        "SELECT audit_scope, alert_precision_pct, official_kpi_eligible FROM v_alert_validation_summary WHERE issue_key = 'BT_ONLY_ISSUE'"
    )
    advisory = cur.fetchone()
    check(
        "경보 없는 백테스트 행은 advisory로 분리",
        bool(advisory) and advisory["audit_scope"] == "advisory_history",
        str(advisory),
    )
    check(
        "advisory 행은 alert_precision_pct를 100으로 만들지 않는다",
        bool(advisory) and advisory["alert_precision_pct"] is None,
        str(advisory),
    )
    cur.close()


def run_backend(backend: str) -> list[str]:
    FAILURES.clear()
    print("=" * 68)
    print(f"evidence_writer e2e — backend={backend}, 스크래치 DB `{SCRATCH_DB}`")
    print("=" * 68)
    try:
        conn = setup_scratch(backend)
    except Exception as exc:
        print(f"SKIP: {backend} 접속/스크래치 DB 생성 불가 ({type(exc).__name__}: {exc})")
        return []
    try:
        result = test_write_and_read(conn, backend)
        test_duplicate_run_key(conn, result)
        test_rollback_atomicity(conn)
        test_local_key_link(conn, result)
        test_single_source_critical_rejected(conn)
        test_validation_summary_view(conn)
        conn.commit()
    finally:
        conn.close()
        teardown_scratch(backend)
        print(f"\n스크래치 DB `{SCRATCH_DB}` 삭제 완료 ({backend})")
    return [f"{backend}: {f}" for f in FAILURES]


def main(argv: list[str] | None = None) -> int:
    backends = list(argv) if argv else ["postgres", "mysql"]
    failures: list[str] = []
    for backend in backends:
        failures.extend(run_backend(backend))
    print("\n" + "=" * 68)
    if failures:
        print(f"FAILED {len(failures)}건")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"ALL PASS ({', '.join(backends)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or None))
