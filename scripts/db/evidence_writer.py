"""
evidence_writer.py — 조기경보 증거 계층 트랜잭션 writer
=======================================================

점수·경보·근거·검증 판정을 한 트랜잭션으로 저장한다.
- run_key 중복 시 실패 (기존 이력 덮어쓰지 않음)
- 실패 시 전체 롤백
- REPLACE INTO 사용 금지 (append-only 증거 보존)
- 완료 후 공식 뷰 4개를 조회해 호출자에게 반환

운영 성과 집계는 TEST fixture를 제외한 뷰 정의를 따른다.

입력 필드·어휘·근거 요건의 규격은 `docs/current/EVIDENCE_WRITER_CONTRACT.md`다.
이 파일은 그 계약의 검사 지점이자 쓰기 경로이며, 계약 버전은 EVIDENCE_CONTRACT_VERSION으로 표시한다.
계약 검사만 돌리려면 DB 접속 없이 `--validate-only`를 쓴다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from dotenv import load_dotenv

_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT = _SCRIPT_DIR.parent.parent
load_dotenv(_ROOT / ".env")

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "international_analysis")

# --- 백엔드 공용 접속 (2026-11-25부터 원천은 PostgreSQL, MySQL은 폴백) --------
# 접속 대상은 scripts/db/db_conn.py의 DB_BACKEND가 결정한다(기본 postgres).
# 이 파일은 두 백엔드에서 같은 계약을 강제하며, 방언 차이는 아래 헬퍼로만 흡수한다.
from db_conn import get_backend as _db_backend  # noqa: E402
from db_conn import get_connection as _unified_connection  # noqa: E402


def get_connection(backend: Optional[str] = None):
    """db_conn 경유 연결. 기존 호출부(인자 없음)와 호환된다."""
    return _unified_connection(backend=backend)


def backend_of(conn) -> str:
    return str(getattr(conn, "backend", None) or _db_backend()).lower()


def is_postgres(conn) -> bool:
    return backend_of(conn) == "postgres"


def database_name(conn) -> str:
    raw = getattr(conn, "raw", conn)
    if is_postgres(conn):
        return raw.info.dbname
    return getattr(raw, "database", None) or MYSQL_DATABASE


def schema_filter(conn) -> str:
    """information_schema 조회에서 현재 스키마만 고르는 조건식."""
    return "table_schema = current_schema()" if is_postgres(conn) else "TABLE_SCHEMA = DATABASE()"


def binary_collate(conn) -> str:
    """대소문자·표기 변형을 구분하기 위한 이진 collation."""
    return 'COLLATE "C"' if is_postgres(conn) else "COLLATE utf8mb4_bin"


def json_cast(conn) -> str:
    """JSONB 컬럼에 문자열을 넣을 때 PG에서만 필요한 캐스트."""
    return "::jsonb" if is_postgres(conn) else ""


def insert_returning_id(cur, conn, sql: str, params) -> int:
    """INSERT 후 새 행 id를 반환한다 (PG는 RETURNING, MySQL은 lastrowid)."""
    if is_postgres(conn):
        cur.execute(sql.rstrip().rstrip(";") + " RETURNING id", params)
        row = cur.fetchone()
        if isinstance(row, dict):
            return int(next(iter(row.values())))
        return int(row[0])
    cur.execute(sql, params)
    return cur.lastrowid


ALERT_LEVELS = frozenset({"WATCH", "WARNING", "CRITICAL"})
LIFECYCLE_STATUSES = frozenset({"active", "resolved", "superseded", "held_for_review"})
EVENT_TYPES = frozenset({"raised", "level_changed", "resolved", "superseded"})
VERDICTS = frozenset(
    {"confirmed", "false_alarm", "missed_signal", "insufficient_evidence", "pending_review"}
)
SIGNAL_FAMILIES = frozenset(
    {"official", "independent", "public", "market", "trade", "llm", "other"}
)
OFFICIAL_VIEWS = (
    "v_dashboard_current_alerts",
    "v_alert_evidence_trace",
    "v_signal_gap_trend",
    "v_alert_validation_summary",
)

# --- 입력 계약 (docs/current/EVIDENCE_WRITER_CONTRACT.md) ---------------------
EVIDENCE_CONTRACT_VERSION = "evidence-contract-v1"
RUN_KEY_MAX_LEN = 36  # scoring_runs.run_key CHAR(36)
CONFIG_HASH_LEN = 64  # scoring_runs.config_hash CHAR(64): sha256 hex만 허용, 접두사 붙이면 잘린다
SOURCE_KEY_MAX_LEN = 191  # alert_validation_audit.source_key VARCHAR(191) UNIQUE
MIN_SOURCES_FOR_CRITICAL = 2
_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_ISSUE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$")


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_dt(value: Any, field_name: str) -> datetime:
    if value is None or value == "":
        raise ValueError(f"{field_name} is required")
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be ISO datetime, got {value!r}") from exc
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def optional_dt(value: Any, field_name: str) -> Optional[datetime]:
    if value is None or value == "":
        return None
    return parse_dt(value, field_name)


def _has_column(cur, conn, table: str, column: str) -> bool:
    cur.execute(
        f"""
        SELECT 1 FROM information_schema.COLUMNS
        WHERE {schema_filter(conn)} AND TABLE_NAME = %s AND COLUMN_NAME = %s
        LIMIT 1
        """,
        (table, column),
    )
    return cur.fetchone() is not None


def ensure_validation_source_key_column(connection=None) -> Dict[str, Any]:
    """alert_validation_audit.source_key(멱등 키)를 존재하지 않을 때만 추가한다.

    계약 §6의 멱등 키 컬럼이다. PG 스키마(postgres_schema.sql)와 MySQL DDL
    (build_database.py) 양쪽에 선언돼 있지만, 이관 이전에 만들어진 DB에서는
    없을 수 있어 재적재 시 중복 방지가 조용히 꺼지는 것을 막는다.
    """
    own_conn = connection is None
    conn = connection or get_connection()
    cur = conn.cursor()
    try:
        if _has_column(cur, conn, "alert_validation_audit", "source_key"):
            return {"added": False, "reason": "already present", "backend": backend_of(conn)}
        if is_postgres(conn):
            cur.execute(
                "ALTER TABLE alert_validation_audit ADD COLUMN source_key VARCHAR(191) DEFAULT NULL"
            )
            cur.execute(
                """
                ALTER TABLE alert_validation_audit
                    ADD CONSTRAINT uq_alert_validation_source_key UNIQUE (source_key)
                """
            )
        else:
            cur.execute(
                """
                ALTER TABLE alert_validation_audit
                    ADD COLUMN source_key VARCHAR(191) NULL,
                    ADD UNIQUE KEY uq_alert_validation_source_key (source_key)
                """
            )
        conn.commit()
        return {"added": True, "reason": "created source_key + unique key", "backend": backend_of(conn)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        if own_conn:
            conn.close()


@dataclass
class RiskScoreInput:
    issue_key: str
    signal_family: str
    metric_name: str
    observed_at: Optional[str] = None
    raw_value: Optional[float] = None
    baseline_value: Optional[float] = None
    normalized_score: Optional[float] = None
    weight: Optional[float] = None
    contribution_score: Optional[float] = None
    confidence_score: Optional[float] = None
    evidence_count: int = 0
    freshness_hours: Optional[float] = None
    quality_status: str = "usable"
    evidence_summary: Optional[str] = None


@dataclass
class SignalGapInput:
    issue_key: str
    snapshot_at: str
    methodology_version: str
    official_score: Optional[float] = None
    independent_score: Optional[float] = None
    public_score: Optional[float] = None
    market_score: Optional[float] = None
    gap_score: Optional[float] = None
    evidence_coverage_pct: Optional[float] = None
    source_diversity: int = 0
    narrative_summary: Optional[str] = None


@dataclass
class EvidenceInput:
    evidence_role: str = "supporting"
    risk_score_ref: Optional[str] = None  # "issue_key|signal_family|metric_name"
    source_table: Optional[str] = None
    source_record_key: Optional[str] = None
    source_url: Optional[str] = None
    evidence_quote: Optional[str] = None
    relevance_score: Optional[float] = None
    observed_at: Optional[str] = None
    content_hash: Optional[str] = None


@dataclass
class AlertInput:
    issue_key: str
    event_type: str
    alert_level: str
    triggered_at: str
    decision_rationale: str
    previous_alert_level: Optional[str] = None
    lifecycle_status: str = "active"
    effective_until: Optional[str] = None
    requires_human_review: bool = True
    evidence: List[EvidenceInput] = field(default_factory=list)
    # payload 안에서 이 경보를 부르는 로별 키. 같은 이슈에 raised + level_changed가
    # 동시에 들어오면 issue_key만으로는 판정을 어떤 이벤트에 걸어야 할지 결정되지 않는다.
    local_key: Optional[str] = None


@dataclass
class ValidationInput:
    issue_key: str
    audit_type: str
    verdict: str
    reviewed_at: str
    rationale: str
    alert_issue_key: Optional[str] = None  # link to alert created in same payload
    expected_alert_level: Optional[str] = None
    observed_outcome: Optional[str] = None
    validation_window_start: Optional[str] = None
    validation_window_end: Optional[str] = None
    reviewer: Optional[str] = None
    evidence_sufficiency: Optional[str] = None
    reference_url: Optional[str] = None
    # 같은 검수 판정을 두 번 적재하지 않기 위한 멱등 키. 없으면 필드에서 파생한다.
    source_key: Optional[str] = None
    alert_local_key: Optional[str] = None  # 같은 payload 안의 alert.local_key를 가리킨다


@dataclass
class ScoringRunPayload:
    run_key: str
    scoring_version: str
    executed_at: str
    config_hash: Optional[str] = None
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    status: str = "completed"
    notes: Optional[str] = None
    scores: List[RiskScoreInput] = field(default_factory=list)
    gaps: List[SignalGapInput] = field(default_factory=list)
    alerts: List[AlertInput] = field(default_factory=list)
    validations: List[ValidationInput] = field(default_factory=list)


class EvidenceWriteError(ValueError):
    """입력 검증 또는 중복 run_key 오류."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceWriteError(message)


def _check_token(value: str, pattern: re.Pattern, max_len: int, field_name: str) -> str:
    text = (value or "").strip()
    _require(bool(text), f"{field_name} is required")
    _require(len(text) <= max_len, f"{field_name} exceeds {max_len} chars: {text!r}")
    _require(
        bool(pattern.match(text)),
        f"{field_name} must match {pattern.pattern}, got {text!r}",
    )
    return text


def _validate_alert_evidence(alert: AlertInput, where: str) -> None:
    """VALIDATION_PLAN §5: 경보는 확인 가능한 URL과 직접 인용을 요구하고 단일 출처 CRITICAL을 금지한다."""
    _require(
        bool(alert.evidence),
        f"{where}: alert has no evidence rows — every Alert Level needs a traceable source",
    )
    urls = {
        e.source_url.strip()
        for e in alert.evidence
        if e.source_url and e.source_url.strip()
    }
    quotes = {
        e.evidence_quote.strip()
        for e in alert.evidence
        if e.evidence_quote and e.evidence_quote.strip()
    }
    _require(bool(urls), f"{where}: no evidence row carries source_url")
    _require(bool(quotes), f"{where}: no evidence row carries evidence_quote")
    if alert.alert_level == "CRITICAL":
        _require(
            len(urls) >= MIN_SOURCES_FOR_CRITICAL,
            f"{where}: CRITICAL needs >= {MIN_SOURCES_FOR_CRITICAL} distinct source_url "
            f"(found {len(urls)}). 단일 출처로는 WARNING 이하로 낮추거나 근거를 추가한다.",
        )


def alert_ref_key(alert: AlertInput) -> str:
    """payload 안에서 이 경보를 식별하는 키. local_key가 없으면 issue_key를 쓴다(레거시 호환)."""
    return (alert.local_key or alert.issue_key).strip()


def derive_validation_source_key(v: ValidationInput) -> str:
    """CSV/검수 행을 두 번 적재하지 위한 결정론 키. 명시는 그대로 쓰고 없으면 파생한다."""
    if v.source_key and v.source_key.strip():
        return v.source_key.strip()[:SOURCE_KEY_MAX_LEN]
    reviewed_at = parse_dt(v.reviewed_at, "validation.reviewed_at").isoformat(sep=" ")
    raw = "|".join(
        [v.issue_key, v.audit_type, v.verdict, reviewed_at, v.reviewer or "", v.rationale]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_payload(payload: ScoringRunPayload) -> None:
    _check_token(payload.run_key, _TOKEN_RE, RUN_KEY_MAX_LEN, "run_key")
    _require(
        bool(payload.scoring_version and payload.scoring_version.strip()),
        "scoring_version is required",
    )
    _require(
        len(payload.scoring_version.strip()) <= 100,
        "scoring_version exceeds 100 chars (VARCHAR(100))",
    )
    parse_dt(payload.executed_at, "executed_at")
    _require(payload.status in {"completed", "failed", "partial"}, f"invalid status: {payload.status}")
    if payload.config_hash:
        _require(
            bool(_HEX64_RE.match(payload.config_hash.strip())),
            "config_hash must be bare 64-char sha256 hex (CHAR(64)); 'sha256:' 접두사는 잘린다",
        )

    score_keys = set()
    for s in payload.scores:
        _check_token(s.issue_key, _ISSUE_KEY_RE, 100, "score.issue_key")
        _require(s.signal_family in SIGNAL_FAMILIES, f"invalid signal_family: {s.signal_family}")
        _require(bool(s.metric_name), "score.metric_name required")
        key = (s.issue_key, s.signal_family, s.metric_name)
        _require(key not in score_keys, f"duplicate score component: {key}")
        score_keys.add(key)

    gap_keys = set()
    for g in payload.gaps:
        _check_token(g.issue_key, _ISSUE_KEY_RE, 100, "gap.issue_key")
        _require(bool(g.methodology_version), "gap.methodology_version required")
        parse_dt(g.snapshot_at, "gap.snapshot_at")
        _require(g.issue_key not in gap_keys, f"duplicate gap for issue: {g.issue_key}")
        gap_keys.add(g.issue_key)

    alert_keys = set()
    ref_keys = set()
    for idx, a in enumerate(payload.alerts):
        _check_token(a.issue_key, _ISSUE_KEY_RE, 100, "alert.issue_key")
        where = f"alerts[{idx}] {a.issue_key}/{a.event_type}"
        _require(a.event_type in EVENT_TYPES, f"invalid event_type: {a.event_type}")
        _require(a.alert_level in ALERT_LEVELS, f"invalid alert_level: {a.alert_level}")
        if a.previous_alert_level:
            _require(
                a.previous_alert_level in ALERT_LEVELS,
                f"invalid previous_alert_level: {a.previous_alert_level}",
            )
        _require(
            a.lifecycle_status in LIFECYCLE_STATUSES,
            f"invalid lifecycle_status: {a.lifecycle_status}",
        )
        _require(bool(a.decision_rationale and a.decision_rationale.strip()), "decision_rationale required")
        parse_dt(a.triggered_at, "alert.triggered_at")
        uniq = (a.issue_key, a.event_type)
        _require(uniq not in alert_keys, f"duplicate alert event: {uniq}")
        alert_keys.add(uniq)
        if a.local_key:
            ref = _check_token(a.local_key, _TOKEN_RE, 100, "alert.local_key")
            _require(ref not in ref_keys, f"duplicate alert local_key: {ref}")
            ref_keys.add(ref)
        _validate_alert_evidence(a, where)
        for e in a.evidence:
            if e.risk_score_ref:
                parts = e.risk_score_ref.split("|")
                _require(len(parts) == 3, f"risk_score_ref must be issue|family|metric: {e.risk_score_ref}")
                ref = (parts[0], parts[1], parts[2])
                _require(ref in score_keys, f"risk_score_ref not in payload scores: {e.risk_score_ref}")

    source_keys = set()
    for idx, v in enumerate(payload.validations):
        _check_token(v.issue_key, _ISSUE_KEY_RE, 100, "validation.issue_key")
        _require(bool(v.audit_type), "validation.audit_type required")
        _require(v.verdict in VERDICTS, f"invalid verdict: {v.verdict}")
        _require(bool(v.rationale and v.rationale.strip()), "validation.rationale required")
        parse_dt(v.reviewed_at, "validation.reviewed_at")
        if v.expected_alert_level:
            _require(
                v.expected_alert_level in ALERT_LEVELS,
                f"invalid expected_alert_level: {v.expected_alert_level}",
            )
        if v.alert_local_key:
            _require(
                v.alert_local_key.strip() in ref_keys,
                f"validations[{idx}].alert_local_key not in payload alerts: {v.alert_local_key}",
            )
        skey = derive_validation_source_key(v)
        _require(skey not in source_keys, f"duplicate validation source_key: {skey}")
        source_keys.add(skey)


def _build(dataclass_type: type, row: Dict[str, Any], where: str, **extra):
    allowed = {f.name for f in dataclass_type.__dataclass_fields__.values()}
    unknown = sorted(set(row) - allowed)
    _require(
        not unknown,
        f"{where} has unknown field(s) {unknown}; allowed: {sorted(allowed)}",
    )
    try:
        return dataclass_type(**row, **extra)
    except TypeError as exc:  # 누락 필드 등
        raise EvidenceWriteError(f"{where}: {exc}") from exc


def payload_from_dict(data: Dict[str, Any]) -> ScoringRunPayload:
    scores = [_build(RiskScoreInput, s, f"scores[{i}]") for i, s in enumerate(data.get("scores", []))]
    gaps = [_build(SignalGapInput, g, f"gaps[{i}]") for i, g in enumerate(data.get("gaps", []))]
    alerts = []
    for i, a in enumerate(data.get("alerts", [])):
        ev = [_build(EvidenceInput, e, f"alerts[{i}].evidence[{j}]") for j, e in enumerate(a.get("evidence", []))]
        body = {k: v for k, v in a.items() if k != "evidence"}
        alerts.append(_build(AlertInput, body, f"alerts[{i}]", evidence=ev))
    validations = [
        _build(ValidationInput, v, f"validations[{i}]") for i, v in enumerate(data.get("validations", []))
    ]
    top = {k: v for k, v in data.items() if k not in {"scores", "gaps", "alerts", "validations"}}
    return _build(
        ScoringRunPayload,
        top,
        "payload",
        scores=scores,
        gaps=gaps,
        alerts=alerts,
        validations=validations,
    )


def _fetch_view_snapshot(cur, issue_keys: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    keys = list(issue_keys)
    for view in OFFICIAL_VIEWS:
        if keys and view in {
            "v_dashboard_current_alerts",
            "v_alert_evidence_trace",
            "v_signal_gap_trend",
            "v_alert_validation_summary",
        }:
            placeholders = ",".join(["%s"] * len(keys))
            try:
                cur.execute(
                    f"SELECT * FROM {view} WHERE issue_key IN ({placeholders}) LIMIT 200",
                    tuple(keys),
                )
            except Exception:
                cur.execute(f"SELECT * FROM {view} LIMIT 50")
        else:
            cur.execute(f"SELECT * FROM {view} LIMIT 50")
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]
        # datetime → iso for JSON safety
        for row in rows:
            for k, v in list(row.items()):
                if isinstance(v, datetime):
                    row[k] = v.isoformat(sep=" ")
        out[view] = rows
    return out


def save_scoring_run(
    payload: ScoringRunPayload,
    *,
    connection=None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """점수·경보·근거·검증을 한 트랜잭션으로 저장한다."""
    validate_payload(payload)
    own_conn = connection is None
    conn = connection or get_connection()
    cur = conn.cursor()

    try:
        cur.execute("SELECT id FROM scoring_runs WHERE run_key = %s", (payload.run_key,))
        existing = cur.fetchone()
        if existing:
            raise EvidenceWriteError(
                f"run_key already exists (id={existing[0]}): {payload.run_key}. "
                "Evidence history is append-only; use a new run_key."
            )

        if dry_run:
            issue_keys = sorted(
                {
                    *(s.issue_key for s in payload.scores),
                    *(g.issue_key for g in payload.gaps),
                    *(a.issue_key for a in payload.alerts),
                    *(v.issue_key for v in payload.validations),
                }
            )
            return {
                "dry_run": True,
                "backend": backend_of(conn),
                "contract_version": EVIDENCE_CONTRACT_VERSION,
                "run_key": payload.run_key,
                "issue_keys": issue_keys,
                "would_insert": {
                    "scoring_runs": 1,
                    "risk_signal_scores": len(payload.scores),
                    "signal_gap_snapshots": len(payload.gaps),
                    "alert_events": len(payload.alerts),
                    "alert_event_evidence": sum(len(a.evidence) for a in payload.alerts),
                    "alert_validation_audit": len(payload.validations),
                },
            }

        scoring_run_id = insert_returning_id(
            cur,
            conn,
            """
            INSERT INTO scoring_runs (
                run_key, scoring_version, config_hash, window_start, window_end,
                executed_at, status, notes
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                payload.run_key,
                payload.scoring_version,
                payload.config_hash,
                optional_dt(payload.window_start, "window_start"),
                optional_dt(payload.window_end, "window_end"),
                parse_dt(payload.executed_at, "executed_at"),
                payload.status,
                payload.notes,
            ),
        )

        score_id_map: Dict[Tuple[str, str, str], int] = {}
        for s in payload.scores:
            score_id = insert_returning_id(
                cur,
                conn,
                """
                INSERT INTO risk_signal_scores (
                    scoring_run_id, issue_key, signal_family, metric_name, observed_at,
                    raw_value, baseline_value, normalized_score, weight, contribution_score,
                    confidence_score, evidence_count, freshness_hours, quality_status,
                    evidence_summary
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    scoring_run_id,
                    s.issue_key,
                    s.signal_family,
                    s.metric_name,
                    optional_dt(s.observed_at, "score.observed_at"),
                    s.raw_value,
                    s.baseline_value,
                    s.normalized_score,
                    s.weight,
                    s.contribution_score,
                    s.confidence_score,
                    int(s.evidence_count or 0),
                    s.freshness_hours,
                    s.quality_status or "usable",
                    s.evidence_summary,
                ),
            )
            score_id_map[(s.issue_key, s.signal_family, s.metric_name)] = score_id

        gap_id_map: Dict[str, int] = {}
        for g in payload.gaps:
            gap_id = insert_returning_id(
                cur,
                conn,
                """
                INSERT INTO signal_gap_snapshots (
                    scoring_run_id, issue_key, snapshot_at, official_score, independent_score,
                    public_score, market_score, gap_score, evidence_coverage_pct,
                    source_diversity, methodology_version, narrative_summary
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    scoring_run_id,
                    g.issue_key,
                    parse_dt(g.snapshot_at, "gap.snapshot_at"),
                    g.official_score,
                    g.independent_score,
                    g.public_score,
                    g.market_score,
                    g.gap_score,
                    g.evidence_coverage_pct,
                    int(g.source_diversity or 0),
                    g.methodology_version,
                    g.narrative_summary,
                ),
            )
            gap_id_map[g.issue_key] = gap_id

        alert_id_map: Dict[str, int] = {}
        alert_by_issue: Dict[str, Tuple[datetime, int]] = {}
        evidence_count = 0
        for a in payload.alerts:
            alert_event_id = insert_returning_id(
                cur,
                conn,
                """
                INSERT INTO alert_events (
                    scoring_run_id, signal_gap_snapshot_id, issue_key, event_type,
                    alert_level, previous_alert_level, lifecycle_status, triggered_at,
                    effective_until, requires_human_review, decision_rationale
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    scoring_run_id,
                    gap_id_map.get(a.issue_key),
                    a.issue_key,
                    a.event_type,
                    a.alert_level,
                    a.previous_alert_level,
                    a.lifecycle_status,
                    parse_dt(a.triggered_at, "alert.triggered_at"),
                    optional_dt(a.effective_until, "alert.effective_until"),
                    bool(a.requires_human_review),
                    a.decision_rationale,
                ),
            )
            alert_id_map[alert_ref_key(a)] = alert_event_id
            triggered = parse_dt(a.triggered_at, "alert.triggered_at")
            prev = alert_by_issue.get(a.issue_key)
            if prev is None or triggered >= prev[0]:
                alert_by_issue[a.issue_key] = (triggered, alert_event_id)
            for e in a.evidence:
                risk_score_id = None
                if e.risk_score_ref:
                    p0, p1, p2 = e.risk_score_ref.split("|")
                    risk_score_id = score_id_map[(p0, p1, p2)]
                cur.execute(
                    """
                    INSERT INTO alert_event_evidence (
                        alert_event_id, risk_signal_score_id, source_table, source_record_key,
                        source_url, evidence_role, evidence_quote, relevance_score,
                        observed_at, content_hash
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        alert_event_id,
                        risk_score_id,
                        e.source_table,
                        e.source_record_key,
                        e.source_url,
                        e.evidence_role or "supporting",
                        e.evidence_quote,
                        e.relevance_score,
                        optional_dt(e.observed_at, "evidence.observed_at"),
                        e.content_hash,
                    ),
                )
                evidence_count += 1

        has_source_key = _has_column(cur, conn, "alert_validation_audit", "source_key")
        validation_ids: List[int] = []
        for v in payload.validations:
            if v.alert_local_key:
                alert_event_id = alert_id_map.get(v.alert_local_key.strip())
            else:
                hit = alert_by_issue.get(v.alert_issue_key or v.issue_key)
                alert_event_id = hit[1] if hit else None
            columns = """
                alert_event_id, issue_key, audit_type, verdict, expected_alert_level,
                observed_outcome, validation_window_start, validation_window_end,
                reviewer, reviewed_at, evidence_sufficiency, rationale, reference_url
            """
            params: List[Any] = [
                alert_event_id,
                v.issue_key,
                v.audit_type,
                v.verdict,
                v.expected_alert_level,
                v.observed_outcome,
                optional_dt(v.validation_window_start, "validation_window_start"),
                optional_dt(v.validation_window_end, "validation_window_end"),
                v.reviewer,
                parse_dt(v.reviewed_at, "validation.reviewed_at"),
                v.evidence_sufficiency,
                v.rationale,
                v.reference_url,
            ]
            if has_source_key:
                columns += ", source_key"
                params.append(derive_validation_source_key(v))
            validation_ids.append(
                insert_returning_id(
                    cur,
                    conn,
                    f"""
                INSERT INTO alert_validation_audit ({columns})
                VALUES ({",".join(["%s"] * len(params))})
                """,
                    tuple(params),
                )
            )

        conn.commit()

        issue_keys = sorted(
            set(alert_by_issue) | set(gap_id_map) | {s.issue_key for s in payload.scores}
        )
        # 커밋 이후의 뷰 조회 실패는 쓰기 실패가 아니다. 증거는 이미 저장됐으므로
        # 조회 문제를 error로 알리고 결과는 그대로 돌려준다(재실행 시 run_key 충돌남).
        views_error: Optional[str] = None
        try:
            views = _fetch_view_snapshot(cur, issue_keys)
        except Exception as exc:
            conn.rollback()  # 조회 실패로 열린 트랜잭션만 정리 (이미 commit됨)
            views = {}
            views_error = f"{type(exc).__name__}: {exc}"

        return {
            "dry_run": False,
            "backend": backend_of(conn),
            "contract_version": EVIDENCE_CONTRACT_VERSION,
            "committed": True,
            "scoring_run_id": scoring_run_id,
            "run_key": payload.run_key,
            "scoring_version": payload.scoring_version,
            "alert_event_ids": alert_id_map,
            "alert_event_ids_by_issue": {k: v[1] for k, v in alert_by_issue.items()},
            "validation_ids": validation_ids,
            "inserted": {
                "risk_signal_scores": len(score_id_map),
                "signal_gap_snapshots": len(gap_id_map),
                "alert_events": len(alert_id_map),
                "alert_event_evidence": evidence_count,
                "alert_validation_audit": len(validation_ids),
            },
            "views": views,
            "views_error": views_error,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        if own_conn:
            conn.close()


def append_validation_audits(
    rows: Sequence[ValidationInput],
    *,
    connection=None,
    dry_run: bool = False,
    skip_duplicates: bool = True,
) -> Dict[str, Any]:
    """alert_validation_audit에만 append. CSV 원본은 건드리지 않는다."""
    for v in rows:
        _require(bool(v.issue_key), "validation.issue_key required")
        _require(bool(v.audit_type) and len(v.audit_type) <= 30, "validation.audit_type invalid or >30 chars")
        _require(v.verdict in VERDICTS, f"invalid verdict: {v.verdict}")
        _require(bool(v.rationale and v.rationale.strip()), "validation.rationale required")
        if v.expected_alert_level:
            _require(
                v.expected_alert_level in ALERT_LEVELS,
                f"invalid expected_alert_level: {v.expected_alert_level}",
            )
        parse_dt(v.reviewed_at, "validation.reviewed_at")

    own_conn = connection is None
    conn = connection or get_connection()
    cur = conn.cursor()
    inserted = 0
    skipped = 0
    unlinked = 0
    ids: List[int] = []
    try:
        has_source_key = _has_column(cur, conn, "alert_validation_audit", "source_key")
        for v in rows:
            reviewed_at = parse_dt(v.reviewed_at, "validation.reviewed_at")
            source_key = derive_validation_source_key(v)
            if skip_duplicates:
                if has_source_key:
                    cur.execute(
                        """
                        SELECT id FROM alert_validation_audit
                        WHERE source_key = %s
                           OR (source_key IS NULL AND issue_key = %s AND audit_type = %s
                               AND verdict = %s AND reviewed_at = %s
                               AND COALESCE(reviewer,'') = COALESCE(%s,'') AND rationale = %s)
                        LIMIT 1
                        """,
                        (
                            source_key,
                            v.issue_key,
                            v.audit_type,
                            v.verdict,
                            reviewed_at,
                            v.reviewer,
                            v.rationale,
                        ),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id FROM alert_validation_audit
                        WHERE issue_key = %s AND audit_type = %s AND verdict = %s
                          AND reviewed_at = %s AND COALESCE(reviewer,'') = COALESCE(%s,'')
                          AND rationale = %s
                        LIMIT 1
                        """,
                        (v.issue_key, v.audit_type, v.verdict, reviewed_at, v.reviewer, v.rationale),
                    )
                if cur.fetchone():
                    skipped += 1
                    continue
            if dry_run:
                inserted += 1
                continue
            alert_event_id = None
            if v.alert_issue_key or v.issue_key:
                cur.execute(
                    """
                    SELECT id FROM alert_events
                    WHERE issue_key = %s
                    ORDER BY triggered_at DESC, id DESC
                    LIMIT 1
                    """,
                    (v.alert_issue_key or v.issue_key,),
                )
                hit = cur.fetchone()
                if hit:
                    alert_event_id = hit[0]
            if alert_event_id is None:
                unlinked += 1
            columns = """
                alert_event_id, issue_key, audit_type, verdict, expected_alert_level,
                observed_outcome, validation_window_start, validation_window_end,
                reviewer, reviewed_at, evidence_sufficiency, rationale, reference_url
            """
            params: List[Any] = [
                alert_event_id,
                v.issue_key,
                v.audit_type,
                v.verdict,
                v.expected_alert_level,
                v.observed_outcome,
                optional_dt(v.validation_window_start, "validation_window_start"),
                optional_dt(v.validation_window_end, "validation_window_end"),
                v.reviewer,
                reviewed_at,
                v.evidence_sufficiency,
                v.rationale,
                v.reference_url,
            ]
            if has_source_key:
                columns += ", source_key"
                params.append(source_key)
            ids.append(
                insert_returning_id(
                    cur,
                    conn,
                    f"""
                INSERT INTO alert_validation_audit ({columns})
                VALUES ({",".join(["%s"] * len(params))})
                """,
                    tuple(params),
                )
            )
            inserted += 1
        if not dry_run:
            conn.commit()
        return {
            "dry_run": dry_run,
            "backend": backend_of(conn),
            "inserted": inserted,
            "skipped_duplicates": skipped,
            "rows_without_alert_link": unlinked,
            "idempotency": "source_key" if has_source_key else "field_match",
            "validation_ids": ids,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        if own_conn:
            conn.close()


def is_test_fixture_issue(issue_key: str) -> bool:
    return bool(issue_key) and (
        issue_key.startswith("TEST_")
        or issue_key.startswith("TEST-")
        or "fixture" in issue_key.lower()
    )


def is_test_fixture_run(run_key: str, scoring_version: str = "") -> bool:
    rk = (run_key or "").upper()
    sv = (scoring_version or "").lower()
    return rk.startswith("TEST-FIXTURE") or "TEST-FIXTURE" in rk or sv == "test-fixture-v1"


def sample_payload() -> Dict[str, Any]:
    """계약에 맞는 payload 예시. `--emit-sample > run.json`으로 뼈대를 받는다."""
    ts = "2026-11-23T09:00:00"
    payload = ScoringRunPayload(
        run_key="RS-20261123090000-00000000",
        scoring_version="risk-signal-consensus-v1",
        executed_at=ts,
        window_start="2026-11-22T09:00:00",
        window_end=ts,
        status="completed",
        config_hash="0" * 64,
        notes="sample run; Alert Level은 calculate_alert_assessment 산출값을 그대로 적재한다.",
        scores=[
            RiskScoreInput(
                issue_key="Middle_East",
                signal_family="official",
                metric_name="official_item_count",
                observed_at=ts,
                raw_value=12.0,
                normalized_score=0.4,
                weight=0.3,
                contribution_score=0.12,
                confidence_score=0.8,
                evidence_count=3,
                evidence_summary="sample official signal",
            ),
            RiskScoreInput(
                issue_key="Middle_East",
                signal_family="market",
                metric_name="freight_spike",
                observed_at=ts,
                raw_value=0.9,
                normalized_score=0.9,
                weight=0.4,
                contribution_score=0.36,
                confidence_score=0.75,
                evidence_count=1,
            ),
        ],
        gaps=[
            SignalGapInput(
                issue_key="Middle_East",
                snapshot_at=ts,
                methodology_version="gap-method-v1",
                official_score=0.4,
                independent_score=0.7,
                gap_score=0.3,
                evidence_coverage_pct=72.5,
                source_diversity=2,
                narrative_summary="sample narrative (탐색적 신호이며 미래 사건을 단정하지 않음)",
            )
        ],
        alerts=[
            AlertInput(
                issue_key="Middle_East",
                local_key="mid-east-raised",
                event_type="raised",
                alert_level="WARNING",
                triggered_at=ts,
                decision_rationale="산식 calculate_alert_assessment가 '경보' → WARNING으로 매핑됨.",
                evidence=[
                    EvidenceInput(
                        risk_score_ref="Middle_East|market|freight_spike",
                        source_table="maritime_chokepoint_signals",
                        source_record_key="HORMUZ-20261123",
                        source_url="https://example.invalid/chokepoint/hormuz",
                        evidence_quote="sample quote",
                        evidence_role="primary",
                        observed_at=ts,
                    )
                ],
            )
        ],
        validations=[
            ValidationInput(
                issue_key="Middle_East",
                audit_type="human_review",
                verdict="pending_review",
                reviewed_at=ts,
                rationale="sample queued for human review; not a prediction.",
                alert_local_key="mid-east-raised",
                reviewer="sample-reviewer",
                source_key="human_review:sample-1",
            )
        ],
    )
    return asdict(payload)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Transactional early-warning evidence writer")
    parser.add_argument("--payload", help="JSON payload path")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="계약 검사만 수행하고 DB에 접속하지 않는다 (생산자 CI용)",
    )
    parser.add_argument("--emit-sample", action="store_true", help="계약 예시 payload를 stdout에 출력")
    parser.add_argument(
        "--ensure-schema",
        action="store_true",
        help="alert_validation_audit.source_key 멱등 컬럼을 없으면 생성",
    )
    parser.add_argument("--print-result", action="store_true")
    parser.add_argument(
        "--backend",
        choices=["postgres", "mysql"],
        default=None,
        help="대상 백엔드 (기본: .env의 DB_BACKEND)",
    )
    args = parser.parse_args(argv)

    if args.backend:
        os.environ["DB_BACKEND"] = args.backend

    if args.emit_sample:
        print(json.dumps(sample_payload(), ensure_ascii=False, indent=2))
        return 0
    if args.ensure_schema:
        print(json.dumps(ensure_validation_source_key_column(), ensure_ascii=False))
        return 0
    if not args.payload:
        parser.error("--payload is required unless --emit-sample/--ensure-schema")

    path = Path(args.payload)
    data = json.loads(path.read_text(encoding="utf-8"))
    payload = payload_from_dict(data)
    if args.validate_only:
        validate_payload(payload)
        print(
            json.dumps(
                {
                    "contract_version": EVIDENCE_CONTRACT_VERSION,
                    "valid": True,
                    "run_key": payload.run_key,
                    "counts": {
                        "scores": len(payload.scores),
                        "gaps": len(payload.gaps),
                        "alerts": len(payload.alerts),
                        "evidence": sum(len(a.evidence) for a in payload.alerts),
                        "validations": len(payload.validations),
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    result = save_scoring_run(payload, dry_run=args.dry_run)
    if args.print_result:
        # Avoid dumping huge view payloads by default in CI logs
        slim = {k: v for k, v in result.items() if k != "views"}
        slim["view_row_counts"] = {vk: len(vv) for vk, vv in result.get("views", {}).items()}
        print(json.dumps(slim, ensure_ascii=False, indent=2, default=str))
    else:
        print(
            f"OK backend={result.get('backend')} run_key={result.get('run_key')} "
            f"dry_run={result.get('dry_run')} "
            f"inserted={result.get('inserted') or result.get('would_insert')}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except EvidenceWriteError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
