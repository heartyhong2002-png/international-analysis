"""
check_evidence_layer.py — 조기경보 증거 계층 읽기 전용 점검
==========================================================

`docs/current/EVIDENCE_WRITER_CONTRACT.md`가 실제로 지켜지고 있는지 DB에서 확인한다.
쓰기는 하지 않는다 (SELECT / information_schema만 사용).

보고 항목:
  1. run 인벤토리 — 운영 run vs TEST fixture run, 최신 운영 실행 시각·경과 시간
  2. 공식 뷰 4개 — 실제 운영 행이 살아 있는지, 어떤 이슈·단계인지
  3. fixture 제외 회귀 — 공식 뷰에서는 0건, 회귀 뷰에서는 존재해야 정상
  4. 스키마/뷰 드리프트 — 계약 필수 컬럼과 create_views.sql 정의가 라이브 DB에 있는지
  5. 무결성 — 근거 없는 경보, source_key 누락, issue_key 표기 충돌

exit code: 문제 없으면 0, warnings가 있으면 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence_writer import (  # noqa: E402
    OFFICIAL_VIEWS,
    backend_of,
    binary_collate,
    database_name,
    get_connection,
    is_postgres,
    schema_filter,
)

_ROOT = Path(__file__).resolve().parents[2]
# 뷰 선언 원천은 백엔드별로 다르다 (MySQL: create_views.sql / PG: postgres_schema.sql)
_MYSQL_VIEWS_SQL = _ROOT / "scripts" / "db" / "create_views.sql"
_PG_VIEWS_SQL = _ROOT / "scripts" / "db" / "postgres_schema.sql"


def _views_sql_path(conn) -> Path:
    return _PG_VIEWS_SQL if is_postgres(conn) else _MYSQL_VIEWS_SQL

FIXTURE_RUN_KEYS = ("TEST-FIXTURE-20261010-00000001",)
FIXTURE_VERSIONS = ("test-fixture-v1",)
REGRESSION_VIEWS = ("v_regression_test_fixture_alerts", "v_regression_test_fixture_evidence")

# 계약상 라이브 DB에 반드시 있어야 하는 컬럼 (build_database.py DDL과 동기)
REQUIRED_COLUMNS: Dict[str, List[str]] = {
    "alert_validation_audit": ["source_key", "alert_event_id", "verdict", "reviewed_at"],
    "alert_events": ["lifecycle_status", "requires_human_review", "decision_rationale"],
    "scoring_runs": ["run_key", "config_hash", "scoring_version"],
}

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _fetch_all(cur, sql: str, params=None) -> List[Dict[str, Any]]:
    cur.execute(sql, params) if params else cur.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _scalar(cur, sql: str, params=None) -> Any:
    cur.execute(sql, params) if params else cur.execute(sql)
    row = cur.fetchone()
    return row[0] if row else None


_QUERY_ERRORS: List[str] = []


def _scalar_safe(cur, sql: str, params=None) -> Any:
    """컬럼/뷰가 없는 드리프트 상태에서도 점검이 죽지 않게 오류는 None으로 처리한다.
    실패 문구는 _QUERY_ERRORS에 남겨, 점검 자체의 버그와 실제 누락을 구분한다."""
    try:
        return _scalar(cur, sql, params)
    except Exception as exc:
        _QUERY_ERRORS.append(f"{type(exc).__name__}: {exc} | {sql.strip()[:90]}")
        return None


def _clean(value: Any) -> Any:
    """PG의 CHAR(n)은 조회 시 오른쪽 공백 패딩을 유지하므로 문자열은 trim한다."""
    return value.strip() if isinstance(value, str) else value


def check_runs(cur, max_age_hours: float) -> Dict[str, Any]:
    runs = _fetch_all(
        cur,
        """
        SELECT id, run_key, scoring_version, status, executed_at,
               (run_key LIKE 'TEST-FIXTURE%%' OR scoring_version IN ({ph})) AS is_fixture
        FROM scoring_runs ORDER BY executed_at DESC
        """.format(ph=",".join(["%s"] * len(FIXTURE_VERSIONS))),
        tuple(FIXTURE_VERSIONS),
    )
    ops = [r for r in runs if not r["is_fixture"]]
    latest = ops[0]["executed_at"] if ops else None
    age_hours = None
    if isinstance(latest, datetime):
        age_hours = round((datetime.now(timezone.utc).replace(tzinfo=None) - latest).total_seconds() / 3600, 1)
    return {
        "ops_runs": len(ops),
        "fixture_runs": len(runs) - len(ops),
        "latest_ops_run": None
        if not ops
        else {"run_key": _clean(ops[0]["run_key"]), "executed_at": str(latest)},
        "latest_ops_age_hours": age_hours,
        "stale": age_hours is not None and age_hours > max_age_hours,
        "issues_in_latest_ops_run": _scalar(
            cur,
            """
            SELECT COUNT(DISTINCT issue_key) FROM risk_signal_scores
            WHERE scoring_run_id = (SELECT id FROM scoring_runs
                                    WHERE run_key NOT LIKE 'TEST-FIXTURE%%'
                                      AND scoring_version NOT IN ({ph})
                                      AND status='completed'
                                    ORDER BY executed_at DESC LIMIT 1)
            """.format(ph=",".join(["%s"] * len(FIXTURE_VERSIONS))),
            tuple(FIXTURE_VERSIONS),
        ),
    }


def check_views(cur, conn) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for view in OFFICIAL_VIEWS:
        out[view] = _scalar_safe(cur, f"SELECT COUNT(*) FROM {view}")
        if out[view] is None:
            out[view] = "MISSING_OR_ERROR"
    out["_current_alerts_sample"] = _fetch_all(
        cur,
        """
        SELECT issue_key, alert_level, alert_status, scored_at, requires_human_review,
               evidence_count, risk_signal_score
        FROM v_dashboard_current_alerts
        ORDER BY scored_at DESC LIMIT 20
        """,
    ) if _scalar_safe(
        cur,
        f"""
        SELECT COUNT(*) FROM information_schema.VIEWS
        WHERE {schema_filter(conn)} AND TABLE_NAME = 'v_dashboard_current_alerts'
        """,
    ) else []
    return out


def check_fixture_regression(cur) -> Dict[str, Any]:
    # fixture는 issue_key가 TEST_*로만 만들어지므로 표기만 보면 4개 뷰 모두에서 확인 가능한다.
    leaks = {
        view: _scalar_safe(cur, f"SELECT COUNT(*) FROM {view} WHERE issue_key LIKE 'TEST%'")
        for view in OFFICIAL_VIEWS
    }
    fixture_rows = {
        view: _scalar_safe(cur, f"SELECT COUNT(*) FROM {view}") for view in REGRESSION_VIEWS
    }
    mismatched_definition = _fixture_definition_mismatch(cur)
    base_fixture_runs = _scalar_safe(
        cur, "SELECT COUNT(*) FROM scoring_runs WHERE run_key LIKE 'TEST-FIXTURE%'"
    )
    visible = {k: v for k, v in leaks.items() if isinstance(v, int) and v > 0}
    return {
        "fixture_rows_in_official_views": leaks,
        "fixture_rows_in_regression_views": fixture_rows,
        "exclusion_ok": not visible,
        "fixture_leaking_views": visible,
        "fixture_present": bool(base_fixture_runs),
        "definition_mismatch": mismatched_definition,
    }


def _fixture_definition_mismatch(cur) -> Optional[Dict[str, Any]]:
    """라이브 fixture run이 이 저장소의 build_fixture_payload()와 같은 모습인지 비교.

    다른 브랜치 도구가 만든 fixture가 남아 있으면 `ensure`이 "이미 있다"고만 보고
    정의를 다시 맞추지 않으므로, 회귀 결과가 파일의 정의와 어긋날 수 있다.
    """
    try:
        from manage_test_fixtures import FIXTURE_RUN_KEY, FIXTURE_VERSION, build_fixture_payload
    except Exception:
        return None
    expected = build_fixture_payload()
    row = _fetch_all(
        cur,
        """
        SELECT sr.id, sr.config_hash,
               (SELECT COUNT(*) FROM risk_signal_scores x WHERE x.scoring_run_id = sr.id) AS scores,
               (SELECT COUNT(*) FROM signal_gap_snapshots x WHERE x.scoring_run_id = sr.id) AS gaps,
               (SELECT COUNT(*) FROM alert_events x WHERE x.scoring_run_id = sr.id) AS alerts
        FROM scoring_runs sr WHERE sr.run_key = %s OR sr.scoring_version = %s
        """,
        (FIXTURE_RUN_KEY, FIXTURE_VERSION),
    )
    if not row:
        return None
    live = row[0]
    want = {
        "scores": len(expected.scores),
        "gaps": len(expected.gaps),
        "alerts": len(expected.alerts),
        "config_hash": expected.config_hash,
    }
    diff = {
        k: {"live": _clean(live[k]), "repo": want[k]}
        for k in want
        if str(_clean(live.get(k))) != str(want[k])
    }
    return diff or None


def check_drift(cur, conn) -> Dict[str, Any]:
    missing_columns = {}
    for table, columns in REQUIRED_COLUMNS.items():
        # 컬럼명 alias를 소문자로 고정한다 — PG는 information_schema 컬럼명이 소문자다.
        have = {
            str(r["col_name"])
            for r in _fetch_all(
                cur,
                f"""
                SELECT COLUMN_NAME AS col_name FROM information_schema.COLUMNS
                WHERE {schema_filter(conn)} AND TABLE_NAME = %s
                """,
                (table,),
            )
        }
        gap = [c for c in columns if c not in have]
        if gap:
            missing_columns[table] = gap

    live_views = {
        str(r["view_name"])
        for r in _fetch_all(
            cur,
            f"SELECT TABLE_NAME AS view_name FROM information_schema.VIEWS WHERE {schema_filter(conn)}",
        )
    }
    views_sql = _views_sql_path(conn)
    declared = set()
    if views_sql.exists():
        declared = set(
            re.findall(r"CREATE OR REPLACE VIEW\s+`?(\w+)`?", views_sql.read_text(encoding="utf-8"))
        )
    return {
        "missing_contract_columns": missing_columns,
        "views_declared_in": views_sql.name,
        "views_only_in_db": sorted(live_views - declared),
        "views_only_in_sql": sorted(declared - live_views),
        "ok": not missing_columns,
    }


def check_integrity(cur, conn) -> Dict[str, Any]:
    # LIKE 이스케이프 문자로 '!'를 쓴다 — 백슬래시는 MySQL/PG의 리터럴 규칙이 달라
    # '!'로 통일하면 양쪽에서 같은 SQL이 동작한다.
    alerts_without_evidence = _scalar_safe(
        cur,
        """
        SELECT COUNT(*) FROM alert_events a
        LEFT JOIN alert_event_evidence e ON e.alert_event_id = a.id
        WHERE e.id IS NULL AND a.issue_key NOT LIKE 'TEST!_%' ESCAPE '!'
        """,
    )
    source_key_null = _scalar_safe(
        cur,
        "SELECT COUNT(*) FROM alert_validation_audit WHERE source_key IS NULL",
    )
    source_key_total = _scalar_safe(cur, "SELECT COUNT(*) FROM alert_validation_audit")
    open_human_review = _scalar_safe(
        cur,
        """
        SELECT COUNT(*) FROM alert_events
        WHERE requires_human_review IS TRUE AND lifecycle_status IN ('active','held_for_review')
          AND issue_key NOT LIKE 'TEST!_%' ESCAPE '!'
        """,
    )
    # DB collation이 case-insensitive라 대소문자 변형은 JOIN에서 우연히 맞지만,
    # RSS_RUSSIA / Russia 처럼 표기 체계가 다르면 경보↔검수 연결이 조용히 끊긴다.
    keys = _fetch_all(
        cur,
        f"""
        SELECT DISTINCT issue_key {binary_collate(conn)} AS issue_key FROM (
            SELECT issue_key FROM alert_events
            UNION ALL SELECT issue_key FROM risk_signal_scores
            UNION ALL SELECT issue_key FROM alert_validation_audit
        ) k
        """,
    )
    by_tokens: Dict[Any, List[str]] = {}
    for r in keys:
        key = str(r["issue_key"])
        tokens = frozenset(t for t in re.split(r"[^0-9A-Za-z가-힣]+", key.lower()) if len(t) >= 3)
        if not tokens:
            continue
        by_tokens.setdefault(tokens, []).append(key)
    collisions = {
        "+".join(sorted(tokens)): sorted(set(group))
        for tokens, group in by_tokens.items()
        if len(set(group)) > 1
    }
    # RSS_RUSSIA / Russia 처럼 접두사만 다른 쌍은 토큰집합이 달라 안 잡히므로 접미사로 한 번 더 본다.
    flat = sorted({str(r["issue_key"]) for r in keys}, key=lambda s: (-len(s), s.lower()))
    normed = {k: re.sub(r"[^0-9a-z가-힣]+", "_", k.lower()).strip("_") for k in flat}
    for i, a in enumerate(flat):
        for b in flat[i + 1 :]:
            na, nb = normed[a], normed[b]
            if na != nb and (na.endswith("_" + nb) or nb.endswith("_" + na)):
                collisions.setdefault(f"{na}|{nb}", sorted({a, b}))
    return {
        "alerts_without_evidence": alerts_without_evidence,
        "validations_total": source_key_total,
        "validations_without_source_key": source_key_null,
        "alerts_waiting_human_review": open_human_review,
        "issue_key_notation_collisions": collisions,
    }


def run_check(max_age_hours: float, backend: Optional[str] = None) -> Dict[str, Any]:
    _QUERY_ERRORS.clear()
    conn = get_connection(backend)
    cur = conn.cursor()
    try:
        report = {
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "backend": backend_of(conn),
            "database": database_name(conn),
            "runs": check_runs(cur, max_age_hours),
            "official_views": check_views(cur, conn),
            "fixture_regression": check_fixture_regression(cur),
            "drift": check_drift(cur, conn),
            "integrity": check_integrity(cur, conn),
        }
    finally:
        cur.close()
        conn.close()

    warnings: List[str] = []
    report["query_errors"] = list(_QUERY_ERRORS)
    if _QUERY_ERRORS:
        warnings.append(f"점검 쿼리 {len(_QUERY_ERRORS)}건 실패 — 스키마 드리프트 또는 점검 스크립트 오류")
    if report["runs"]["ops_runs"] == 0:
        warnings.append("운영 scoring_runs가 0건 — 공식 뷰에 실제 운영 행이 없다")
    if report["runs"]["stale"]:
        warnings.append(
            f"최신 운영 run이 {report['runs']['latest_ops_age_hours']}시간 전 (임계 {max_age_hours}h)"
        )
    if report["fixture_regression"]["fixture_leaking_views"]:
        warnings.append(
            f"TEST fixture가 공식 뷰에 노출됨 — 뷰 제외 조건 회귀 필요: "
            f"{report['fixture_regression']['fixture_leaking_views']}"
        )
    if not report["fixture_regression"]["fixture_present"]:
        warnings.append("TEST fixture가 베이스에 없음 — manage_test_fixtures.py ensure 실행")
    if report["fixture_regression"]["definition_mismatch"]:
        warnings.append(
            f"라이브 TEST fixture가 저장소 정의와 다름(회귀 신뢰 저하): "
            f"{report['fixture_regression']['definition_mismatch']}"
        )
    if report["drift"]["missing_contract_columns"]:
        warnings.append(f"계약 필수 컬럼 누락: {report['drift']['missing_contract_columns']}")
    if report["drift"]["views_only_in_db"] or report["drift"]["views_only_in_sql"]:
        warnings.append(
            f"{report['drift']['views_declared_in']}과 라이브 뷰 정의가 어긋남 (드리프트)"
        )
    if report["integrity"]["alerts_without_evidence"]:
        warnings.append(
            f"근거가 0건인 경보 {report['integrity']['alerts_without_evidence']}건 (VALIDATION_PLAN §5 위반)"
        )
    if report["integrity"]["issue_key_notation_collisions"]:
        warnings.append(
            f"issue_key 표기 충돌로 경보↔검수 JOIN이 깨질 수 있음: "
            f"{report['integrity']['issue_key_notation_collisions']}"
        )
    report["warnings"] = warnings
    return report


def _print_human(report: Dict[str, Any]) -> None:
    print(
        f"# 증거 계층 점검 @ {report['checked_at']} "
        f"(backend={report['backend']}, db={report['database']})"
    )
    runs = report["runs"]
    print(
        f"- 운영 run {runs['ops_runs']}건 / fixture run {runs['fixture_runs']}건 / "
        f"최신 운영 실행 {runs['latest_ops_age_hours']}시간 전 "
        f"({(runs['latest_ops_run'] or {}).get('run_key', '-')})"
    )
    print(f"- 최신 운영 run의 점수 대상 이슈 {runs['issues_in_latest_ops_run']}개")
    for view in OFFICIAL_VIEWS:
        print(f"  - {view}: {report['official_views'][view]}행")
    for row in report["official_views"]["_current_alerts_sample"]:
        print(
            f"    * {row['issue_key']} {row['alert_level']} / {row['alert_status']} / "
            f"score={row['risk_signal_score']} / evidence={row['evidence_count']} / {row['scored_at']}"
        )
    integ = report["integrity"]
    print(
        f"- 경보 대기열 {integ['alerts_waiting_human_review']}건, 근거 없는 경보 "
        f"{integ['alerts_without_evidence']}건, source_key 없는 검수 "
        f"{integ['validations_without_source_key']}/{integ['validations_total']}건"
    )
    if integ["issue_key_notation_collisions"]:
        print(f"  ! issue_key 표기 변형(같은 주제 다른 키): {integ['issue_key_notation_collisions']}")
    print(
        f"- fixture 회귀: 공식뷰 {report['fixture_regression']['fixture_rows_in_official_views']} / "
        f"회귀뷰 {report['fixture_regression']['fixture_rows_in_regression_views']}"
    )
    if report["fixture_regression"]["definition_mismatch"]:
        print(f"  ! fixture 정의 차이: {report['fixture_regression']['definition_mismatch']}")
    drift = report["drift"]
    print(
        f"- 드리프트: 누락 컬럼 {drift['missing_contract_columns'] or '없음'}, "
        f"DB 전용 뷰 {drift['views_only_in_db'] or '없음'}, SQL 전용 뷰 {drift['views_only_in_sql'] or '없음'}"
    )
    if report["warnings"]:
        print("## warnings")
        for w in report["warnings"]:
            print(f"  ! {w}")
    else:
        print("## warnings: 없음")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only early-warning evidence layer check")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    parser.add_argument(
        "--max-age-hours",
        type=float,
        default=72.0,
        help="최신 운영 run이 이보다 오래되면 stale 경고",
    )
    parser.add_argument(
        "--backend",
        choices=["postgres", "mysql"],
        default=None,
        help="점검할 백엔드 (기본: .env의 DB_BACKEND, 실패 시 MySQL 폴백)",
    )
    args = parser.parse_args(argv)

    report = run_check(args.max_age_hours, backend=args.backend)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        _print_human(report)
    return 1 if report["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
