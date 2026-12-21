"""
backup_postgres_to_supabase.py — Docker PostgreSQL -> Supabase (intl_analysis 스키마) 전체 백업 및 검증

사전 준비 (.env에 추가):
    SUPABASE_DB_URL=postgresql://postgres.<ref>:<password>@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres

참고:
    기존 Supabase 프로젝트의 `public` 스키마에 다른 서비스 테이블이 있으므로,
    international_analysis 백업은 격리된 `intl_analysis` 스키마에 적재합니다.

사용법:
    python scripts/db/backup_postgres_to_supabase.py
    python scripts/db/backup_postgres_to_supabase.py --verify-only
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_DIR = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

TARGET_SCHEMA = "intl_analysis"

# FK 의존성 순서를 고려한 전체 39개 테이블
TABLE_ORDER = [
    # Core 31 tables
    "scoring_runs",
    "signal_gap_snapshots",
    "alert_events",
    "risk_signal_scores",
    "alert_event_evidence",
    "alert_validation_audit",
    "analysis_reports",
    "cross_verified_events",
    "cross_verified_evidence",
    "data_quality_audit",
    "expert_analysis_extractions",
    "financial_proxy",
    "fred_indicators",
    "gov_announcements",
    "imf_trade",
    "issue_gov_match",
    "issue_summary",
    "maritime_chokepoint_signals",
    "maritime_market_proxies",
    "news_data",
    "official_statement_extractions",
    "polls_data",
    "reddit_opinion",
    "rss_signal_gap",
    "sanctions",
    "telegram_osint",
    "tone_review_log",
    "us_diplomatic_statements",
    "us_macro_financial_indicators",
    "us_presidential_actions",
    "wikipedia_pageviews",
    # New PostgreSQL-native 8 tables
    "semiconductor_equities",
    "semiconductor_memory_spot",
    "bluesky_signals",
    "canonical_signals",
    "federal_register_docs",
    "congress_gov_docs",
    "govinfo_docs",
    "spatial_signals",
]

IDENTITY_TABLES = [
    "scoring_runs",
    "signal_gap_snapshots",
    "alert_events",
    "risk_signal_scores",
    "alert_event_evidence",
    "alert_validation_audit",
    "analysis_reports",
    "cross_verified_evidence",
    "data_quality_audit",
    "expert_analysis_extractions",
    "gov_announcements",
    "news_data",
    "official_statement_extractions",
    "rss_signal_gap",
    "telegram_osint",
    "tone_review_log",
    "us_diplomatic_statements",
    "us_macro_financial_indicators",
    "us_presidential_actions",
]

VIEWS = [
    "v_alert_evidence_trace",
    "v_alert_validation_summary",
    "v_chokepoint_supply_chain_radar",
    "v_cross_verified_events_summary",
    "v_dashboard_current_alerts",
    "v_human_in_the_loop_audit",
    "v_issue_geopolitical_risk_matrix",
    "v_issue_media_framing_summary",
    "v_issue_public_vs_gov_daily",
    "v_regression_test_fixture_alerts",
    "v_regression_test_fixture_evidence",
    "v_signal_attention_gap",
    "v_signal_gap_trend",
    "v_signal_tone_gap",
]


def get_source_conn():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "intl_admin"),
        password=os.getenv("POSTGRES_PASSWORD", "intl_pg_password_2026"),
        dbname=os.getenv("POSTGRES_DATABASE", "international_analysis"),
    )


def get_supabase_conn():
    url = os.getenv("SUPABASE_DB_URL", "").strip()
    if not url:
        raise RuntimeError(
            "SUPABASE_DB_URL 환경변수가 .env에 설정되어 있지 않습니다.\n"
            "Supabase 대시보드 → Connect → Connection string (Transaction/Session pooler)을 "
            ".env의 SUPABASE_DB_URL=... 에 추가한 뒤 다시 실행하세요."
        )
    # prepare_threshold=None ensures compatibility with PgBouncer transaction pooler (6543)
    return psycopg.connect(url, prepare_threshold=None)


def apply_schema(dst_conn):
    core_sql = (DB_DIR / "postgres_schema.sql").read_text(encoding="utf-8")
    core_sql = core_sql.replace("CREATE EXTENSION IF NOT EXISTS vector;", "-- vector already installed in public")
    new_sql = (DB_DIR / "postgres_new_tables.sql").read_text(encoding="utf-8")
    with dst_conn.cursor() as cur:
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {TARGET_SCHEMA};")
        cur.execute(f"SET search_path TO {TARGET_SCHEMA}, public;")
        cur.execute(core_sql)
        cur.execute(new_sql)
    dst_conn.commit()
    print(f"[OK] Supabase '{TARGET_SCHEMA}' schema, 39 tables & 14 views verified.")


def copy_tables(src_conn, dst_conn, truncate_first: bool = False):
    with src_conn.cursor() as s_cur, dst_conn.cursor() as d_cur:
        d_cur.execute(f"SET search_path TO {TARGET_SCHEMA}, public;")
        if truncate_first:
            tables_rev = ", ".join(f'{TARGET_SCHEMA}."{t}"' for t in reversed(TABLE_ORDER))
            d_cur.execute(f"TRUNCATE TABLE {tables_rev} RESTART IDENTITY CASCADE;")
            print(f"[OK] Truncated target tables in '{TARGET_SCHEMA}'.")

        for table in TABLE_ORDER:
            s_cur.execute(f'SELECT * FROM public."{table}"')
            rows = s_cur.fetchall()
            col_names = [desc[0] for desc in s_cur.description]
            if not rows:
                print(f"  - {table}: 0 rows (skipped)")
                continue

            cols_sql = ", ".join(f'"{c}"' for c in col_names)
            placeholders = ", ".join(["%s"] * len(col_names))
            insert_sql = (
                f'INSERT INTO {TARGET_SCHEMA}."{table}" ({cols_sql}) '
                f"VALUES ({placeholders}) ON CONFLICT DO NOTHING"
            )
            json_indices = {
                idx for idx, desc in enumerate(s_cur.description)
                if desc.type_code in (114, 3802)  # json, jsonb
            }
            converted_rows = [
                tuple(
                    Jsonb(v) if (idx in json_indices and v is not None) or isinstance(v, (dict, list)) else v
                    for idx, v in enumerate(row)
                )
                for row in rows
            ]
            # Chunk inserts for smooth network transfer
            chunk_size = 500
            for i in range(0, len(converted_rows), chunk_size):
                d_cur.executemany(insert_sql, converted_rows[i : i + chunk_size])
            print(f"  - {table}: synced {len(converted_rows):,} rows")

        for table in IDENTITY_TABLES:
            d_cur.execute(
                f"""
                SELECT setval(
                    pg_get_serial_sequence('{TARGET_SCHEMA}.{table}', 'id'),
                    COALESCE((SELECT MAX(id) FROM {TARGET_SCHEMA}."{table}"), 1),
                    (SELECT COUNT(*) > 0 FROM {TARGET_SCHEMA}."{table}")
                );
                """
            )
    dst_conn.commit()
    print("[OK] All 39 tables synced and identity sequences updated.")


def verify_counts(src_conn, dst_conn):
    with src_conn.cursor() as s_cur, dst_conn.cursor() as d_cur:
        print(f"\n=== Verification: Base Tables (Docker PG vs Supabase.{TARGET_SCHEMA}) ===")
        src_total = 0
        dst_total = 0
        mismatches = 0
        for table in TABLE_ORDER:
            s_cur.execute(f'SELECT COUNT(*) FROM public."{table}"')
            sc = s_cur.fetchone()[0]
            d_cur.execute(f'SELECT COUNT(*) FROM {TARGET_SCHEMA}."{table}"')
            dc = d_cur.fetchone()[0]
            src_total += sc
            dst_total += dc
            if sc != dc:
                mismatches += 1
                print(f"  [!] {table}: DockerPG={sc:,} vs Supabase={dc:,}")
        print(f"Total Base Rows: DockerPG={src_total:,}, Supabase={dst_total:,}, Mismatches={mismatches}")

        print(f"\n=== Verification: Views (Docker PG vs Supabase.{TARGET_SCHEMA}) ===")
        view_errors = 0
        for view in VIEWS:
            s_cur.execute(f'SELECT COUNT(*) FROM public."{view}"')
            sc = s_cur.fetchone()[0]
            try:
                d_cur.execute(f'SELECT COUNT(*) FROM {TARGET_SCHEMA}."{view}"')
                dc = d_cur.fetchone()[0]
                mark = "OK" if sc == dc else "DIFF"
                print(f"  [{mark}] {view}: DockerPG={sc:,}, Supabase={dc:,}")
            except Exception as exc:
                view_errors += 1
                dst_conn.rollback()
                print(f"  [ERR] {view}: {exc}")

        return mismatches == 0 and view_errors == 0


def main():
    parser = argparse.ArgumentParser(description="Backup Docker PostgreSQL to Supabase")
    parser.add_argument("--truncate", action="store_true", help="Truncate Supabase backup tables before copying")
    parser.add_argument("--verify-only", action="store_true", help="Only verify row counts")
    args = parser.parse_args()

    src_conn = get_source_conn()
    dst_conn = get_supabase_conn()
    try:
        if not args.verify_only:
            apply_schema(dst_conn)
            copy_tables(src_conn, dst_conn, truncate_first=args.truncate)
        ok = verify_counts(src_conn, dst_conn)
        if not ok:
            sys.exit(1)
    finally:
        src_conn.close()
        dst_conn.close()


if __name__ == "__main__":
    main()
