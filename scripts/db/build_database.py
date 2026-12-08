"""
build_database.py — 산발적인 CSV/JSON 수집 결과를 MySQL로 통합
================================================================

지금까지 issue_data_collector.py / gov_announcements_collector.py가
쏟아낸 결과물은 각자 다른 폴더에 CSV/JSON으로 흩어져 있습니다:

    data/issues/issues_summary_{date}.csv
    data/issues/{issue}_wikipedia_30days.csv
    data/issues/imf_trade_pairs.csv
    data/issues/fred_indicators_{date}.csv       (v5.3에서 새로 저장되기 시작)
    data/issues/sanctions_{date}.csv             (v5.3에서 새로 저장되기 시작)
    data/gov_announcements/all_announcements_{date}.json

이 스크립트는 이 파일들을 전부 읽어서 정규화된 MySQL 데이터베이스로
합칩니다. 목적은 두 가지:

  1. 흩어진 CSV들을 JOIN/GROUP BY로 바로 질의할 수 있게 만들기
     (포트폴리오에서 "SQL 다룰 줄 안다"를 실제로 보여줄 자료)
  2. 매번 실행마다 덮어써지던 데이터(issues_summary, fred, sanctions는
     날짜별 파일이라 이미 누적되지만, wikipedia/imf_trade는 파일 자체가
     매번 덮어써짐)를 DB에 축적해서, 나중에 "시간에 따른 추세"까지
     분석할 수 있는 기반을 만들기.

설계 원칙:
  - 모든 테이블에 collected_date(그 데이터가 어느 실행에서 왔는지)와
    source_file(어느 파일에서 왔는지)을 남겨서 이력 추적이 가능하게 함.
  - PRIMARY KEY / UNIQUE 제약을 걸고 REPLACE INTO / INSERT IGNORE를 써서,
    이 스크립트를 여러 번 실행해도(=재수집 후 재실행) 중복이 쌓이지 않고
    최신 값으로 안전하게 덮어쓰이도록 함(멱등성).

중복 데이터 자동 정리 (v1.3):
  gov_announcements는 (1) 같은 발표가 여러 source 카테고리에 크로스포스팅
  되거나 (2) 과거 MOFA RSS 인코딩 버그로 제목이 깨진 채 들어오는 두 가지
  이유로 중복이 생길 수 있었습니다. 이제 매 실행마다 자동으로:
    1. dedupe_gov_announcements() — 기존 중복/깨진 행을 감지해서 CSV로
       백업한 뒤 삭제 (정상 버전이 아예 없이 깨진 채로만 남은 행은 유일한
       데이터라 자동 삭제하지 않고 경고만 출력합니다)
    2. ensure_gov_link_unique() — gov_announcements.link에 UNIQUE 제약을
       걸어서, 이후로는 크로스포스팅 중복이 DB 레벨에서 자동 차단되게 함
  더 이상 scripts/check_duplicates.py 등을 손으로 돌릴 필요 없이, 이
  스크립트(=run_pipeline.py) 실행 한 번으로 다 처리됩니다.

준비물 (최초 1회):
    pip install mysql-connector-python python-dotenv

    .env 파일에 아래 항목 추가 (없으면 기본값 사용):
        MYSQL_HOST=localhost
        MYSQL_PORT=3306
        MYSQL_USER=root
        MYSQL_PASSWORD=여기에_비밀번호
        MYSQL_DATABASE=international_analysis   (없으면 자동으로 이 이름으로 생성)

사용법:
    python scripts/build_database.py
"""

import argparse
import csv
import glob
import json
import os
import re
import sys
from datetime import datetime

import mysql.connector
from mysql.connector import errorcode
from dotenv import load_dotenv

load_dotenv()

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# NOTE (수정 사항 v1.1 — 작업 디렉터리 문제): cwd와 무관하게 프로젝트 루트 기준.
# NOTE (2026-11-03): gov 산출물은 `data/gov_announcements/`로 통일(폰 --sync-git 대응).
# issues는 당분간 기존 `scripts/data/issues/`를 유지한다(gitignore·대용량).
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS_DIR = os.path.dirname(_SCRIPT_DIR)
_PROJECT_ROOT = os.path.dirname(_SCRIPTS_DIR)
ISSUES_DIR = os.path.join(_SCRIPTS_DIR, "data", "issues")
GOV_DIR = os.path.join(_PROJECT_ROOT, "data", "gov_announcements")

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "international_analysis")

DATE_IN_FILENAME_RE = re.compile(r"(\d{8})")

# (수정 사항 v1.3 — 자동 중복/인코딩 정리) 과거 MOFA EUC-KR 오디코딩 버그처럼
# 제목이 깨진 경우를 잡아내는 패턴. À-ÿ가 2글자 이상 연속되거나 치환문자(�)가
# 있으면 인코딩이 깨진 것으로 간주.
BROKEN_TITLE_RE = re.compile(r"[À-ÿ]{2,}|�")


def is_broken_title(title):
    return bool(BROKEN_TITLE_RE.search(title or ""))


def extract_date_from_filename(path):
    """
    파일명에 박힌 YYYYMMDD를 뽑아서 'YYYY-MM-DD'로 반환.
    날짜가 없는 파일(예: imf_trade_pairs.csv)은 파일의 수정 시각을
    collected_date로 대신 사용합니다 (그래도 "언제 수집된 스냅샷인지"는
    남겨야 하니까).
    """
    m = DATE_IN_FILENAME_RE.search(os.path.basename(path))
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y%m%d").strftime("%Y-%m-%d")
        except ValueError:
            pass
    return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")


def clean(v):
    """
    pandas가 만드는 NaN/NaT나 numpy 스칼라 타입을 MySQL 커넥터가 그대로
    못 받는 경우가 있어서, 파라미터로 넘기기 전에 전부 순수 파이썬
    None/int/float/str로 정리합니다.
    """
    try:
        import pandas as pd
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):  # numpy.int64, numpy.float64 등
        return v.item()
    return v


def ensure_database_exists():
    """
    MYSQL_DATABASE가 없으면 생성합니다. (server에는 접속하되 아직
    database는 선택하지 않은 커넥션을 씀)
    """
    conn = mysql.connector.connect(
        host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER, password=MYSQL_PASSWORD,
    )
    cur = conn.cursor()
    cur.execute(
        f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}` "
        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    conn.commit()
    cur.close()
    conn.close()


def get_connection():
    return mysql.connector.connect(
        host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER, password=MYSQL_PASSWORD,
        database=MYSQL_DATABASE,
    )


def create_schema(conn):
    cur = conn.cursor()

    # 컬럼 길이는 utf8mb4(글자당 4바이트) 기준으로 복합 PRIMARY/UNIQUE KEY가
    # InnoDB 인덱스 길이 제한(기본 3072바이트)을 넘지 않도록 여유 있게 잡았습니다.
    statements = [
        """
        CREATE TABLE IF NOT EXISTS issue_summary (
            issue           VARCHAR(100) NOT NULL,
            collected_date  VARCHAR(10)  NOT NULL,
            intensity       DOUBLE,
            article_count   DOUBLE,
            last_updated    VARCHAR(50),
            source_file     VARCHAR(500),
            PRIMARY KEY (issue, collected_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS wikipedia_pageviews (
            issue           VARCHAR(100) NOT NULL,
            keyword         VARCHAR(150) NOT NULL,
            date            VARCHAR(10)  NOT NULL,
            wiki_title      VARCHAR(300),
            article_count   INT,
            collected_date  VARCHAR(10)  NOT NULL,
            source_file     VARCHAR(500),
            PRIMARY KEY (issue, keyword, date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS gov_announcements (
            id              INT AUTO_INCREMENT PRIMARY KEY,
            source          VARCHAR(100) NOT NULL,
            source_type     VARCHAR(50)  DEFAULT 'official_statement',
            title           VARCHAR(255) NOT NULL,
            link            TEXT,
            pub_date        VARCHAR(60)  NOT NULL,
            description     TEXT,
            collected_date  VARCHAR(10)  NOT NULL,
            source_file     VARCHAR(500),
            UNIQUE KEY uniq_announcement (source, title, pub_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS issue_gov_match (
            announcement_id INT NOT NULL,
            issue           VARCHAR(100) NOT NULL,
            PRIMARY KEY (announcement_id, issue),
            FOREIGN KEY (announcement_id) REFERENCES gov_announcements(id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS official_statement_extractions (
            id                  INT AUTO_INCREMENT PRIMARY KEY,
            announcement_id     INT NOT NULL,
            extracted_entity    VARCHAR(200),
            statement_date      VARCHAR(60),
            mentioned_countries VARCHAR(500),
            key_claim           TEXT,
            policy_action       TEXT,
            extraction_model    VARCHAR(100),
            extracted_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (announcement_id) REFERENCES gov_announcements(id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS tone_review_log (
            id                  INT AUTO_INCREMENT PRIMARY KEY,
            article_id          VARCHAR(64) NOT NULL,
            announcement_id     INT NULL,
            language            VARCHAR(10),
            issue_ids           VARCHAR(200),
            continent           VARCHAR(50),
            countries_involved  VARCHAR(255),
            tag_status          VARCHAR(50),
            source_type         VARCHAR(50),
            outlet_bias         VARCHAR(50),
            title               VARCHAR(500),
            link                TEXT,
            llm_label           VARCHAR(20),
            llm_evidence_quote  TEXT,
            human_label         VARCHAR(20),
            correction_note     TEXT,
            reviewed_at         DATETIME NULL,
            collected_at        VARCHAR(50),
            created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_article_id (article_id),
            INDEX idx_announcement_id (announcement_id),
            UNIQUE KEY uniq_review_article (article_id, issue_ids(100)),
            FOREIGN KEY (announcement_id) REFERENCES gov_announcements(id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS expert_analysis_extractions (
            id                 INT AUTO_INCREMENT PRIMARY KEY,
            article_id         VARCHAR(64) NOT NULL,
            source_name        VARCHAR(200),
            author_or_org      VARCHAR(200),
            key_argument       TEXT,
            forecast           TEXT,
            forecast_horizon   VARCHAR(100),
            evidence_basis     TEXT,
            stance_toward      VARCHAR(200),
            extraction_model   VARCHAR(100),
            extracted_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uniq_expert_article (article_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS fred_indicators (
            indicator       VARCHAR(100) NOT NULL,
            date            VARCHAR(10)  NOT NULL,
            value           DOUBLE,
            collected_date  VARCHAR(10)  NOT NULL,
            source_file     VARCHAR(500),
            PRIMARY KEY (indicator, date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS sanctions (
            country         VARCHAR(50) NOT NULL,
            collected_date  VARCHAR(10) NOT NULL,
            iso2            VARCHAR(5),
            count           INT,
            last_update     VARCHAR(50),
            status          VARCHAR(50),
            source_file     VARCHAR(500),
            PRIMARY KEY (country, collected_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS imf_trade (
            pair            VARCHAR(20) NOT NULL,
            year            INT         NOT NULL,
            flow            VARCHAR(20) NOT NULL,
            collected_date  VARCHAR(10) NOT NULL,
            description     VARCHAR(200),
            value_usd       DOUBLE,
            source_file     VARCHAR(500),
            PRIMARY KEY (pair, year, flow, collected_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS scoring_runs (
            id              BIGINT AUTO_INCREMENT PRIMARY KEY,
            run_key         CHAR(36) NOT NULL,
            scoring_version VARCHAR(100) NOT NULL,
            config_hash     CHAR(64) NULL,
            window_start    DATETIME NULL,
            window_end      DATETIME NULL,
            executed_at     DATETIME NOT NULL,
            status          VARCHAR(30) NOT NULL DEFAULT 'completed',
            notes           TEXT,
            created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_scoring_runs_run_key (run_key),
            INDEX idx_scoring_runs_executed (executed_at, status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS risk_signal_scores (
            id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
            scoring_run_id      BIGINT NOT NULL,
            issue_key           VARCHAR(100) NOT NULL,
            signal_family       VARCHAR(50) NOT NULL,
            metric_name         VARCHAR(100) NOT NULL,
            observed_at         DATETIME NULL,
            raw_value           DOUBLE NULL,
            baseline_value      DOUBLE NULL,
            normalized_score    DECIMAL(8,4) NULL,
            weight              DECIMAL(8,4) NULL,
            contribution_score  DECIMAL(10,4) NULL,
            confidence_score    DECIMAL(5,4) NULL,
            evidence_count      INT NOT NULL DEFAULT 0,
            freshness_hours     DECIMAL(10,2) NULL,
            quality_status      VARCHAR(30) NOT NULL DEFAULT 'usable',
            evidence_summary    TEXT,
            created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_risk_score_component (scoring_run_id, issue_key, signal_family, metric_name),
            INDEX idx_risk_scores_issue_run (issue_key, scoring_run_id),
            FOREIGN KEY (scoring_run_id) REFERENCES scoring_runs(id)
                ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS signal_gap_snapshots (
            id                    BIGINT AUTO_INCREMENT PRIMARY KEY,
            scoring_run_id        BIGINT NOT NULL,
            issue_key             VARCHAR(100) NOT NULL,
            snapshot_at           DATETIME NOT NULL,
            official_score        DECIMAL(10,4) NULL,
            independent_score     DECIMAL(10,4) NULL,
            public_score          DECIMAL(10,4) NULL,
            market_score          DECIMAL(10,4) NULL,
            gap_score             DECIMAL(10,4) NULL,
            evidence_coverage_pct DECIMAL(5,2) NULL,
            source_diversity      INT NOT NULL DEFAULT 0,
            methodology_version   VARCHAR(100) NOT NULL,
            narrative_summary     TEXT,
            created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_signal_gap_snapshot (scoring_run_id, issue_key),
            INDEX idx_signal_gap_issue_time (issue_key, snapshot_at),
            FOREIGN KEY (scoring_run_id) REFERENCES scoring_runs(id)
                ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS alert_events (
            id                      BIGINT AUTO_INCREMENT PRIMARY KEY,
            scoring_run_id          BIGINT NOT NULL,
            signal_gap_snapshot_id  BIGINT NULL,
            issue_key               VARCHAR(100) NOT NULL,
            event_type              VARCHAR(30) NOT NULL,
            alert_level             VARCHAR(20) NOT NULL,
            previous_alert_level    VARCHAR(20) NULL,
            lifecycle_status        VARCHAR(30) NOT NULL DEFAULT 'active',
            triggered_at            DATETIME NOT NULL,
            effective_until         DATETIME NULL,
            requires_human_review   BOOLEAN NOT NULL DEFAULT TRUE,
            decision_rationale      TEXT NOT NULL,
            created_at              DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_alert_event (scoring_run_id, issue_key, event_type),
            INDEX idx_alert_events_issue_status (issue_key, lifecycle_status, triggered_at),
            INDEX idx_alert_events_triggered (triggered_at),
            FOREIGN KEY (scoring_run_id) REFERENCES scoring_runs(id)
                ON DELETE RESTRICT,
            FOREIGN KEY (signal_gap_snapshot_id) REFERENCES signal_gap_snapshots(id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS alert_event_evidence (
            id                    BIGINT AUTO_INCREMENT PRIMARY KEY,
            alert_event_id        BIGINT NOT NULL,
            risk_signal_score_id  BIGINT NULL,
            source_table          VARCHAR(100) NULL,
            source_record_key     VARCHAR(255) NULL,
            source_url            TEXT NULL,
            evidence_role         VARCHAR(30) NOT NULL DEFAULT 'supporting',
            evidence_quote        TEXT NULL,
            relevance_score       DECIMAL(5,4) NULL,
            observed_at           DATETIME NULL,
            content_hash          CHAR(64) NULL,
            created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_alert_evidence_event (alert_event_id),
            INDEX idx_alert_evidence_source (source_table, source_record_key),
            FOREIGN KEY (alert_event_id) REFERENCES alert_events(id)
                ON DELETE CASCADE,
            FOREIGN KEY (risk_signal_score_id) REFERENCES risk_signal_scores(id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS alert_validation_audit (
            id                    BIGINT AUTO_INCREMENT PRIMARY KEY,
            alert_event_id        BIGINT NULL,
            issue_key             VARCHAR(100) NOT NULL,
            audit_type            VARCHAR(30) NOT NULL,
            verdict               VARCHAR(40) NOT NULL,
            expected_alert_level  VARCHAR(20) NULL,
            observed_outcome      VARCHAR(100) NULL,
            validation_window_start DATETIME NULL,
            validation_window_end DATETIME NULL,
            reviewer              VARCHAR(100) NULL,
            reviewed_at           DATETIME NOT NULL,
            evidence_sufficiency  VARCHAR(30) NULL,
            rationale             TEXT NOT NULL,
            reference_url         TEXT NULL,
            source_key            VARCHAR(191) NULL,
            created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_alert_validation_issue_time (issue_key, reviewed_at),
            INDEX idx_alert_validation_verdict (verdict),
            UNIQUE KEY uq_alert_validation_source_key (source_key),
            FOREIGN KEY (alert_event_id) REFERENCES alert_events(id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS data_quality_audit (
            id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
            action_type         VARCHAR(50) NOT NULL,
            target_table        VARCHAR(100) NOT NULL,
            affected_record_ids JSON NULL,
            affected_row_count  INT NOT NULL DEFAULT 0,
            reason              TEXT NOT NULL,
            backup_path         VARCHAR(500) NULL,
            is_dry_run          BOOLEAN NOT NULL DEFAULT FALSE,
            executed_by         VARCHAR(100) NOT NULL DEFAULT 'system',
            executed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_quality_audit_target_time (target_table, executed_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS analysis_reports (
            id              INT AUTO_INCREMENT PRIMARY KEY,
            report_type     VARCHAR(50) NOT NULL,
            title           VARCHAR(255) NOT NULL,
            issue_key       VARCHAR(100) NOT NULL DEFAULT 'ALL',
            intensity       INT DEFAULT NULL,
            file_path       VARCHAR(500) NOT NULL,
            content         LONGTEXT NOT NULL,
            content_hash    CHAR(64) NULL,
            scoring_run_id  BIGINT NULL,
            alert_event_id  BIGINT NULL,
            collected_date  VARCHAR(20) NOT NULL,
            created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uk_report_type_issue_date (report_type, issue_key, collected_date),
            INDEX idx_reports_alert (alert_event_id),
            FOREIGN KEY (scoring_run_id) REFERENCES scoring_runs(id)
                ON DELETE SET NULL,
            FOREIGN KEY (alert_event_id) REFERENCES alert_events(id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS polls_data (
            poll_id VARCHAR(100) PRIMARY KEY,
            source_org VARCHAR(100),
            region VARCHAR(100),
            title VARCHAR(300),
            published VARCHAR(50),
            link TEXT,
            survey_topic VARCHAR(200),
            target_population VARCHAR(200),
            survey_metrics TEXT,
            sentiment VARCHAR(50),
            geopolitical_implication TEXT,
            summary TEXT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS reddit_opinion (
            post_id VARCHAR(100) PRIMARY KEY,
            subreddit VARCHAR(100),
            title VARCHAR(300),
            link TEXT,
            published VARCHAR(50),
            content TEXT,
            sentiment VARCHAR(50),
            key_controversy_keywords VARCHAR(255),
            summary_ko TEXT,
            collected_at VARCHAR(50)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS news_data (
            id INT AUTO_INCREMENT PRIMARY KEY,
            date VARCHAR(50),
            title VARCHAR(300),
            source VARCHAR(100),
            url TEXT,
            UNIQUE KEY uniq_news (title(255), date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS rss_signal_gap (
            id INT AUTO_INCREMENT PRIMARY KEY,
            region VARCHAR(50),
            source_type VARCHAR(50),
            feed_url TEXT,
            title VARCHAR(300),
            summary TEXT,
            link TEXT,
            published_date VARCHAR(50),
            scraped_at VARCHAR(50),
            UNIQUE KEY uniq_link (link(768))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS telegram_osint (
            id INT AUTO_INCREMENT PRIMARY KEY,
            region VARCHAR(50),
            channel_id VARCHAR(100),
            message_content TEXT,
            scraped_at VARCHAR(50),
            UNIQUE KEY uniq_msg (channel_id, scraped_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS financial_proxy (
            ticker VARCHAR(50) PRIMARY KEY,
            asset_name VARCHAR(100),
            price_1_month_ago DOUBLE,
            price_latest DOUBLE,
            monthly_change_percent DOUBLE,
            risk_signal VARCHAR(50),
            updated_at VARCHAR(50)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS us_diplomatic_statements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            date VARCHAR(50),
            category VARCHAR(100),
            title VARCHAR(300),
            link TEXT,
            description TEXT,
            source VARCHAR(100),
            UNIQUE KEY uniq_us_dip (link(768))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS us_macro_financial_indicators (
            id INT AUTO_INCREMENT PRIMARY KEY,
            date VARCHAR(50),
            value DOUBLE,
            series_id VARCHAR(50),
            indicator_name VARCHAR(200),
            category VARCHAR(100),
            UNIQUE KEY uniq_us_mac (series_id, date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS us_presidential_actions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            date VARCHAR(50),
            type VARCHAR(100),
            title VARCHAR(300),
            executive_order_number VARCHAR(50),
            abstract TEXT,
            html_url TEXT,
            pdf_url TEXT,
            source VARCHAR(100),
            UNIQUE KEY uniq_us_pres (html_url(768))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
    ]
    for stmt in statements:
        cur.execute(stmt)
    conn.commit()
    cur.close()


def ensure_schema_migrations(conn):
    """
    이미 생성되어 있는 기존 테이블에 신규 컬럼이 없을 경우 ALTER TABLE로 안전하게 추가합니다.
    """
    cur = conn.cursor()

    def add_column_if_missing(table, column, definition):
        cur.execute("""
            SELECT COUNT(*) FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s AND column_name = %s
        """, (MYSQL_DATABASE, table, column))
        if cur.fetchone()[0] == 0:
            cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
            conn.commit()
            print(f"  ✓ {table}.{column} 컬럼 추가 완료")
    # 1. gov_announcements.source_type
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.columns
        WHERE table_schema = %s AND table_name = 'gov_announcements' AND column_name = 'source_type'
    """, (MYSQL_DATABASE,))
    if cur.fetchone()[0] == 0:
        try:
            cur.execute("""
                ALTER TABLE gov_announcements
                ADD COLUMN source_type VARCHAR(50) DEFAULT 'official_statement' AFTER source
            """)
            conn.commit()
            print("  🔒 gov_announcements에 source_type 컬럼 추가 완료")
        except mysql.connector.Error as e:
            print(f"  ⚠ gov_announcements.source_type 추가 실패: {e}")

    # analysis_reports는 경보 판단 자체가 아니라 산출물입니다. 다만 어떤 점수
    # 실행/경보에서 나왔는지는 추적할 수 있어야 증거 묶음으로 활용할 수 있습니다.
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.tables
        WHERE table_schema = %s AND table_name = 'analysis_reports'
    """, (MYSQL_DATABASE,))
    if cur.fetchone()[0]:
        try:
            add_column_if_missing("analysis_reports", "content_hash", "CHAR(64) NULL AFTER content")
            add_column_if_missing("analysis_reports", "scoring_run_id", "BIGINT NULL AFTER content_hash")
            add_column_if_missing("analysis_reports", "alert_event_id", "BIGINT NULL AFTER scoring_run_id")
            add_column_if_missing(
                "analysis_reports", "updated_at",
                "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at",
            )
        except mysql.connector.Error as e:
            print(f"  ⚠ analysis_reports 증거 연결 컬럼 추가 실패: {e}")
    cur.close()


def parse_datetime_safe(dt_str):
    """
    ISO 또는 기타 문자열 형태의 datetime을 MySQL DATETIME(YYYY-MM-DD HH:MM:SS) 형식으로 변환하거나 None을 반환.
    """
    if not dt_str or not str(dt_str).strip():
        return None
    s = str(dt_str).strip()
    try:
        if "T" in s:
            s = s.split("+")[0].split("Z")[0]
            return datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M:%S")
        return s[:19]
    except Exception:
        return None


def load_issue_summary(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{ISSUES_DIR}/issues_summary_*.csv"))
    total = 0
    for path in files:
        collected_date = extract_date_from_filename(path)
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                REPLACE INTO issue_summary
                    (issue, collected_date, intensity, article_count, last_updated, source_file)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (clean(row["issue"]), collected_date, clean(row.get("intensity")),
                  clean(row.get("article_count")), clean(row.get("last_updated")), path))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ issue_summary: {total}행 적재 ({len(files)}개 파일)")


def load_wikipedia_pageviews(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{ISSUES_DIR}/*_wikipedia_30days.csv"))
    total = 0
    for path in files:
        issue_name = os.path.basename(path).replace("_wikipedia_30days.csv", "")
        collected_date = extract_date_from_filename(path)
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            date_val = str(row["date"])
            if len(date_val) == 8 and date_val.isdigit():
                date_val = f"{date_val[:4]}-{date_val[4:6]}-{date_val[6:]}"
            article_count = clean(row.get("article_count"))
            cur.execute("""
                REPLACE INTO wikipedia_pageviews
                    (issue, keyword, date, wiki_title, article_count, collected_date, source_file)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (issue_name, clean(row["keyword"]), date_val, clean(row.get("wiki_title")),
                  int(article_count) if article_count is not None else None,
                  collected_date, path))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ wikipedia_pageviews: {total}행 적재 ({len(files)}개 이슈 파일)")


def load_gov_announcements(conn):
    cur = conn.cursor(buffered=True)

    # NOTE (수정 사항 v1.2 — issue_gov_match 스테일 데이터 버그): 이 테이블은
    # JSON의 matched_issues를 그대로 옮겨 적은 "파생 데이터"라서, 원본 텍스트가
    # 아니라 매칭 로직(키워드 리스트)이 바뀌면 예전에 잘못 매칭된 행도 같이
    # 지워져야 함. 근데 지금까지는 INSERT IGNORE만 써서, 키워드를 고쳐도(예:
    # Iran_Nuclear에서 bare "iran" 제거) 예전에 이미 들어간 잘못된 매칭 행이
    # 안 지워지고 그대로 남아있었음. issue_gov_match는 gov_announcements를
    # 참조만 하는 쪽이라(다른 테이블이 얘를 참조하지 않음) TRUNCATE해도 안전
    # 하니, 매번 실행할 때마다 완전히 비우고 현재 JSON 기준으로 다시 채움.
    cur.execute("TRUNCATE TABLE issue_gov_match")
    conn.commit()

    files = sorted(glob.glob(f"{GOV_DIR}/all_announcements_*.json"))
    total_items, total_matches = 0, 0
    for path in files:
        collected_date = extract_date_from_filename(path)
        with open(path, "r", encoding="utf-8") as f:
            items = json.load(f)
        for item in items:
            source = (item.get("source") or "")[:100]
            source_type = (item.get("source_type") or "official_statement")[:50]
            title = (item.get("title") or "")[:255]
            pub_date = (item.get("pub_date") or "")[:60]

            cur.execute("""
                INSERT IGNORE INTO gov_announcements
                    (source, source_type, title, link, pub_date, description, collected_date, source_file)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (source, source_type, title, item.get("link"), pub_date,
                  item.get("description"), collected_date, path))
            total_items += 1

            # NOTE (수정 사항 v1.3): link에 UNIQUE 제약이 걸려 있으면(두 번째
            # 실행부터), 같은 발표가 다른 source 카테고리로 재수집될 때 INSERT
            # IGNORE가 link 충돌로 무시됩니다. 그러면 이 아래 SELECT를
            # source+title+pub_date로 하면(그 source로는 애초에 안 들어갔으니)
            # 못 찾아서 issue_gov_match 매칭을 놓치게 됩니다. link가 있으면
            # link로 먼저 찾고, 없을 때만 기존 방식으로 폴백합니다.
            link_val = item.get("link")
            if link_val:
                cur.execute("SELECT id, source_type FROM gov_announcements WHERE link = %s", (link_val,))
            else:
                cur.execute("""
                    SELECT id, source_type FROM gov_announcements WHERE source = %s AND title = %s AND pub_date = %s
                """, (source, title, pub_date))
            row = cur.fetchone()
            if not row:
                continue
            announcement_id = row[0]
            if (not row[1] or row[1] == 'official_statement') and item.get("source_type"):
                cur.execute("UPDATE gov_announcements SET source_type = %s WHERE id = %s", (source_type, announcement_id))

            for issue in item.get("matched_issues", []):
                cur.execute("""
                    INSERT IGNORE INTO issue_gov_match (announcement_id, issue)
                    VALUES (%s, %s)
                """, (announcement_id, issue))
                total_matches += 1
    conn.commit()
    cur.close()
    print(f"  ✓ gov_announcements: {total_items}건 처리, issue_gov_match {total_matches}건 매칭 "
          f"({len(files)}개 파일)")


def dedupe_gov_announcements(conn):
    """
    (수정 사항 v1.3 — 자동 중복/인코딩 정리) 매 실행마다 gov_announcements를
    자동으로 정리합니다. 예전엔 scripts/check_duplicates.py로 직접 확인하고
    scripts/dedupe_gov_announcements.py / clean_orphan_broken.py를 손으로
    돌려야 했는데, 이제 파이프라인 안에서 매번 자동으로 처리합니다.

    정리 기준 두 가지:
      1. 같은 link(원문 URL)가 여러 source 카테고리에 크로스포스팅되어
         중복 적재된 경우 — id가 가장 작은 1건만 남기고 나머지 삭제.
         (깨진 제목이 섞여 있으면 정상 제목을 우선 남김)
      2. 과거 MOFA 인코딩 버그처럼 제목이 깨진 행 — 같은 link에 정상 버전이
         있으면 깨진 쪽만 삭제.

    정상 버전이 아예 없이 깨진 채로만 유일하게 존재하는 행(orphan)은 그
    자체가 유일한 데이터라서 자동으로 지우지 않고 경고만 출력합니다 —
    재수집 전에는 복구가 안 되니 사람이 보고 판단해야 함.

    삭제 대상은 실행 전에 항상 CSV로 백업합니다.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT id, source, title, link, pub_date, description, collected_date, source_file
        FROM gov_announcements
        WHERE link IS NOT NULL AND link != ''
        ORDER BY link, id
    """)
    rows = cur.fetchall()

    groups = {}
    for r in rows:
        groups.setdefault(r["link"], []).append(r)

    to_delete = []
    for link, items in groups.items():
        if len(items) < 2:
            continue
        clean_candidates = [r for r in items if not is_broken_title(r["title"])]
        if not clean_candidates:
            continue  # 전부 깨짐 → orphan 경고 단계에서 별도로 다룸
        keep = min(clean_candidates, key=lambda r: r["id"])
        for r in items:
            if r["id"] != keep["id"]:
                to_delete.append(r)

    if to_delete:
        backup_path = os.path.join(
            _SCRIPT_DIR, "..",
            f"auto_deleted_gov_duplicates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        with open(backup_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(to_delete[0].keys()))
            writer.writeheader()
            writer.writerows(to_delete)
        ids = [r["id"] for r in to_delete]
        format_strings = ",".join(["%s"] * len(ids))
        cur.execute(f"DELETE FROM gov_announcements WHERE id IN ({format_strings})", ids)
        conn.commit()
        print(f"  🧹 자동 정리: 중복/깨진 행 {len(to_delete)}건 삭제 "
              f"(백업: {os.path.basename(backup_path)})")
    else:
        print("  🧹 자동 정리: 삭제할 중복 없음")

    # orphan(정상 버전 없이 깨진 채로만 남은 행) — 삭제하지 않고 경고만
    deleted_ids = {r["id"] for r in to_delete}
    cur.execute("""
        SELECT id, title, link, collected_date FROM gov_announcements
        WHERE title REGEXP '[À-ÿ]{2,}|�'
    """)
    remaining_broken = [r for r in cur.fetchall() if r["id"] not in deleted_ids]
    if remaining_broken:
        ids_preview = ", ".join(str(r["id"]) for r in remaining_broken[:10])
        print(f"  ⚠ 정상 버전 없이 깨진 채로만 남은 행 {len(remaining_broken)}건 발견 — "
              f"유일한 데이터라 자동 삭제하지 않았습니다. id: {ids_preview}"
              f"{' ...' if len(remaining_broken) > 10 else ''}")
        print("     → 재수집으로 정상 버전이 들어오면 다음 실행 때 자동으로 정리됩니다.")

    cur.close()


def ensure_gov_link_unique(conn):
    """
    (수정 사항 v1.3) gov_announcements.link에 UNIQUE 인덱스를 걸어서, 이후로는
    같은 발표가 여러 source 카테고리로 재수집돼도 DB가 스키마 레벨에서 자동
    차단하도록 합니다 (INSERT IGNORE가 알아서 무시함) — 이게 근본 해결책이고,
    dedupe_gov_announcements()는 이미 들어간 과거 데이터를 치우는 사후 처리.

    link가 TEXT 컬럼이라 prefix length가 필요합니다 (768자 = utf8mb4 기준
    InnoDB 인덱스 3072바이트 한도). 기존 중복이 남아있으면 ALTER가 실패하니
    반드시 dedupe_gov_announcements() 다음에 호출해야 합니다.
    이미 제약이 있으면 아무것도 하지 않고 조용히 넘어갑니다.
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.statistics
        WHERE table_schema = %s AND table_name = 'gov_announcements' AND index_name = 'uniq_link'
    """, (MYSQL_DATABASE,))
    if cur.fetchone()[0] > 0:
        cur.close()
        return
    try:
        cur.execute("ALTER TABLE gov_announcements ADD UNIQUE KEY uniq_link (link(768))")
        conn.commit()
        print("  🔒 gov_announcements.link에 UNIQUE 제약 추가 완료 "
              "— 앞으로 크로스포스팅 중복은 DB가 자동 차단합니다")
    except mysql.connector.Error as e:
        print(f"  ⚠ link UNIQUE 제약 추가 실패 (중복이 아직 남아있을 수 있음): {e}")
    cur.close()


def load_fred_indicators(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{ISSUES_DIR}/fred_indicators_*.csv"))
    total = 0
    for path in files:
        collected_date = extract_date_from_filename(path)
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            date_val = str(row["date"])[:10]
            cur.execute("""
                REPLACE INTO fred_indicators
                    (indicator, date, value, collected_date, source_file)
                VALUES (%s, %s, %s, %s, %s)
            """, (clean(row["indicator"]), date_val, clean(row.get("value")),
                  collected_date, path))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ fred_indicators: {total}행 적재 ({len(files)}개 파일)")


def load_sanctions(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{ISSUES_DIR}/sanctions_*.csv"))
    total = 0
    for path in files:
        collected_date = extract_date_from_filename(path)
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            count_val = clean(row.get("count"))
            cur.execute("""
                REPLACE INTO sanctions
                    (country, collected_date, iso2, count, last_update, status, source_file)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (clean(row["country"]), collected_date, clean(row.get("iso2")),
                  int(count_val) if count_val is not None else None,
                  clean(row.get("last_update")), clean(row.get("status")), path))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ sanctions: {total}행 적재 ({len(files)}개 파일)")


def load_imf_trade(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{ISSUES_DIR}/imf_trade_pairs.csv"))
    total = 0
    for path in files:
        collected_date = extract_date_from_filename(path)
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                REPLACE INTO imf_trade
                    (pair, year, flow, collected_date, description, value_usd, source_file)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (clean(row["pair"]), int(row["year"]), clean(row["flow"]), collected_date,
                  clean(row.get("description")), clean(row.get("value_usd")), path))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ imf_trade: {total}행 적재 ({len(files)}개 파일)")


def load_tone_review_logs(conn):
    """
    review_log.csv 및 local_expert_review_log.csv의 톤 검수 내역을 tone_review_log에 적재합니다.
    """
    review_files = []
    for d in [os.path.join(_PROJECT_ROOT, "data"), os.path.join(_SCRIPTS_DIR, "data")]:
        for pattern in ["review_log*.csv", "*expert_review_log*.csv"]:
            review_files.extend(glob.glob(os.path.join(d, pattern)))
    review_files = sorted(set(review_files))
    if not review_files:
        return

    cur = conn.cursor()
    total = 0
    for path in review_files:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    article_id = (row.get("article_id") or "").strip()
                    if not article_id:
                        continue
                    language = clean(row.get("language"))
                    issue_ids = clean(row.get("issue_ids") or row.get("issue_id"))
                    continent = clean(row.get("continent"))
                    countries = clean(row.get("countries_involved"))
                    tag_status = clean(row.get("tag_status"))
                    source_type = clean(row.get("source_type"))
                    outlet_bias = clean(row.get("outlet_bias"))
                    title = clean(row.get("title"))
                    if title and len(str(title)) > 500:
                        title = str(title)[:500]
                    link = clean(row.get("link"))
                    llm_label = clean(row.get("llm_label"))
                    evidence = clean(row.get("llm_evidence_quote"))
                    human_label = clean(row.get("human_label"))
                    correction_note = clean(row.get("correction_note"))
                    reviewed_at = parse_datetime_safe(row.get("reviewed_at"))
                    collected_at = clean(row.get("collected_at"))

                    cur.execute("""
                        REPLACE INTO tone_review_log
                            (article_id, language, issue_ids, continent, countries_involved,
                             tag_status, source_type, outlet_bias, title, link,
                             llm_label, llm_evidence_quote, human_label, correction_note,
                             reviewed_at, collected_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (article_id, language, str(issue_ids) if issue_ids else None,
                          continent, str(countries) if countries else None, tag_status,
                          source_type, outlet_bias, title, link, llm_label, evidence,
                          human_label, correction_note, reviewed_at, collected_at))
                    total += 1
        except Exception as e:
            print(f"  ⚠ {os.path.basename(path)} 읽기 실패: {e}")
    conn.commit()
    cur.close()
    print(f"  ✓ tone_review_log: {total}행 적재 ({len(review_files)}개 파일)")


def load_expert_analysis_extractions(conn):
    """
    local_expert_review_log.csv 등에서 전문가 분석 구조화 추출 결과를 expert_analysis_extractions에 적재합니다.
    """
    expert_files = []
    for d in [os.path.join(_PROJECT_ROOT, "data"), os.path.join(_SCRIPTS_DIR, "data")]:
        expert_files.extend(glob.glob(os.path.join(d, "*expert_review_log*.csv")))
    expert_files = sorted(set(expert_files))
    if not expert_files:
        return

    cur = conn.cursor()
    total = 0
    for path in expert_files:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    article_id = (row.get("article_id") or "").strip()
                    if not article_id:
                        continue
                    author_or_org = clean(row.get("author_or_org"))
                    key_argument = clean(row.get("key_argument"))
                    forecast = clean(row.get("forecast"))
                    if not (author_or_org or key_argument or forecast):
                        continue

                    source_name = clean(row.get("source_name"))
                    forecast_horizon = clean(row.get("forecast_horizon"))
                    evidence_basis = clean(row.get("evidence_basis"))
                    stance_toward = clean(row.get("stance_toward"))
                    extraction_model = clean(row.get("extraction_model"))

                    cur.execute("""
                        REPLACE INTO expert_analysis_extractions
                            (article_id, source_name, author_or_org, key_argument, forecast,
                             forecast_horizon, evidence_basis, stance_toward, extraction_model)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (article_id, source_name, author_or_org, key_argument, forecast,
                          forecast_horizon, evidence_basis, stance_toward, extraction_model))
                    total += 1
        except Exception as e:
            print(f"  ⚠ {os.path.basename(path)} 전문가 분석 적재 실패: {e}")
    conn.commit()
    cur.close()
    print(f"  ✓ expert_analysis_extractions: {total}행 적재 ({len(expert_files)}개 파일)")



def load_polls_data(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/polls/*.csv"))
    total = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                REPLACE INTO polls_data
                    (poll_id, source_org, region, title, published, link, survey_topic, target_population, survey_metrics, sentiment, geopolitical_implication, summary)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (str(row.get('poll_id')), clean(row.get('source_org')), clean(row.get('region')), clean(row.get('title'))[:300] if row.get('title') else None, clean(row.get('published')), clean(row.get('link')), clean(row.get('survey_topic')), clean(row.get('target_population')), clean(row.get('survey_metrics')), clean(row.get('sentiment')), clean(row.get('geopolitical_implication')), clean(row.get('summary'))))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ polls_data: {total}행 적재 ({len(files)}개 파일)")

def load_reddit_opinion(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/reddit_signals/*.csv"))
    total = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                REPLACE INTO reddit_opinion
                    (post_id, subreddit, title, link, published, content, sentiment, key_controversy_keywords, summary_ko, collected_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (str(row.get('post_id')), clean(row.get('subreddit')), clean(row.get('title'))[:300] if row.get('title') else None, clean(row.get('link')), clean(row.get('published')), clean(row.get('content')), clean(row.get('sentiment')), clean(row.get('key_controversy_keywords')), clean(row.get('summary_ko')), clean(row.get('collected_at'))))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ reddit_opinion: {total}행 적재 ({len(files)}개 파일)")

def load_news_data(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/news_data*.csv"))
    total = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            title = clean(row.get('Title'))
            if not title: continue
            cur.execute("""
                INSERT IGNORE INTO news_data
                    (date, title, source, url)
                VALUES (%s, %s, %s, %s)
            """, (clean(row.get('Date')), title[:300], clean(row.get('Source')), clean(row.get('URL'))))
            total += 1
    conn.commit()
    cur.close()
    print(f"  ✓ news_data: {total}행 적재 ({len(files)}개 파일)")

def load_signal_gap(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/signal_gap/rss_signal_gap*.csv"))
    total_rss = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                INSERT IGNORE INTO rss_signal_gap
                    (region, source_type, feed_url, title, summary, link, published_date, scraped_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (clean(row.get('Region')), clean(row.get('Source_Type')), clean(row.get('Feed_URL')), clean(row.get('Title'))[:300] if row.get('Title') else None, clean(row.get('Summary')), clean(row.get('Link')), clean(row.get('Published_Date')), clean(row.get('Scraped_At'))))
            total_rss += 1
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/signal_gap/telegram_osint*.csv"))
    total_tg = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                INSERT IGNORE INTO telegram_osint
                    (region, channel_id, message_content, scraped_at)
                VALUES (%s, %s, %s, %s)
            """, (clean(row.get('Region')), clean(row.get('Channel_ID')), clean(row.get('Message_Content')), clean(row.get('Scraped_At'))))
            total_tg += 1
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/signal_gap/financial_proxy*.csv"))
    total_fin = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                REPLACE INTO financial_proxy
                    (ticker, asset_name, price_1_month_ago, price_latest, monthly_change_percent, risk_signal, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (clean(row.get('Ticker')), clean(row.get('Asset_Name')), clean(row.get('Price_1_Month_Ago')), clean(row.get('Price_Latest')), clean(row.get('Monthly_Change_Percent')), clean(row.get('Risk_Signal')), clean(row.get('Updated_At'))))
            total_fin += 1
    conn.commit()
    cur.close()
    print(f"  ✓ signal_gap: RSS {total_rss}행, Telegram {total_tg}행, Financial {total_fin}행 적재")

def load_us_signals(conn):
    import pandas as pd
    cur = conn.cursor()
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/us_signals/us_diplomatic_statements*.csv"))
    t1 = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                INSERT IGNORE INTO us_diplomatic_statements
                    (date, category, title, link, description, source)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (clean(row.get('date')), clean(row.get('category')), clean(row.get('title'))[:300] if row.get('title') else None, clean(row.get('link')), clean(row.get('description')), clean(row.get('source'))))
            t1 += 1
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/us_signals/us_macro_financial*.csv"))
    t2 = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                INSERT IGNORE INTO us_macro_financial_indicators
                    (date, value, series_id, indicator_name, category)
                VALUES (%s, %s, %s, %s, %s)
            """, (clean(row.get('date')), clean(row.get('value')), clean(row.get('series_id')), clean(row.get('indicator_name')), clean(row.get('category'))))
            t2 += 1
    files = sorted(glob.glob(f"{_PROJECT_ROOT}/data/us_signals/us_presidential_actions*.csv"))
    t3 = 0
    for path in files:
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            cur.execute("""
                INSERT IGNORE INTO us_presidential_actions
                    (date, type, title, executive_order_number, abstract, html_url, pdf_url, source)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (clean(row.get('date')), clean(row.get('type')), clean(row.get('title'))[:300] if row.get('title') else None, str(clean(row.get('executive_order_number')))[:50], clean(row.get('abstract')), clean(row.get('html_url')), clean(row.get('pdf_url')), clean(row.get('source'))))
            t3 += 1
    conn.commit()
    cur.close()
    print(f"  ✓ us_signals: Dip {t1}행, Mac {t2}행, Act {t3}행 적재")


def load_us_gov_apis(conn):
    """Federal Register / Congress.gov / GovInfo 3대 미국 정부 API JSON을 기존 스키마(gov_announcements, us_presidential_actions)에 적재한다."""
    cur = conn.cursor(buffered=True)
    today_str = datetime.now().strftime("%Y-%m-%d")
    gov_cnt, pres_cnt = 0, 0

    sources = [
        (
            "Federal_Register_API",
            os.path.join(_PROJECT_ROOT, "data", "federal_register", "federal_register_latest.json"),
        ),
        (
            "Congress_Gov_API",
            os.path.join(_PROJECT_ROOT, "data", "congress_gov", "congress_gov_latest.json"),
        ),
        (
            "GovInfo_API",
            os.path.join(_PROJECT_ROOT, "data", "govinfo", "govinfo_latest.json"),
        ),
        (
            "SEC_EDGAR_API",
            os.path.join(_PROJECT_ROOT, "data", "sec_edgar", "sec_edgar_latest.json"),
        ),
    ]

    for source_label, json_path in sources:
        if not os.path.exists(json_path):
            continue
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                items = json.load(f)
        except Exception as exc:
            print(f"  ⚠ {source_label} JSON 읽기 실패 ({json_path}): {exc}")
            continue
        if not isinstance(items, list):
            continue

        for item in items:
            if not isinstance(item, dict):
                continue
            title = (item.get("title") or "").strip()[:255]
            if not title:
                continue
            link = (item.get("html_url") or item.get("source_url") or item.get("api_url") or "").strip() or None
            pub_date = str(item.get("publication_date") or today_str)[:60]
            doc_type = str(item.get("doc_type") or "official_statement")[:50]
            desc = (item.get("abstract") or item.get("summary") or "").strip()
            collected_date = str(item.get("observed_at") or today_str)[:10]

            cur.execute("""
                INSERT IGNORE INTO gov_announcements
                    (source, source_type, title, link, pub_date, description, collected_date, source_file)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (source_label, doc_type, title, link, pub_date, desc, collected_date, json_path))
            gov_cnt += cur.rowcount

            # 대통령 문서(Federal Register PRESDOCU / GovInfo CPD)는 us_presidential_actions에도 함께 적재
            col_code = (item.get("collection_code") or "").upper()
            if doc_type in ("Presidential Document", "presidential_document") or col_code == "CPD":
                eo_num = str(item.get("executive_order_number") or "")[:50] or None
                pdf_url = (item.get("pdf_url") or "").strip() or None
                cur.execute("""
                    INSERT IGNORE INTO us_presidential_actions
                        (date, type, title, executive_order_number, abstract, html_url, pdf_url, source)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (pub_date[:50], doc_type[:100], title[:300], eo_num, desc, link, pdf_url, source_label))
                pres_cnt += cur.rowcount

    conn.commit()
    cur.close()
    print(f"  ✓ us_gov_apis: gov_announcements +{gov_cnt}건, us_presidential_actions +{pres_cnt}건 신규 적재")


def create_analytics_views(conn):
    """
    scripts/create_views.sql을 읽어서 포트폴리오용 고급 분석 뷰 4종을 생성/갱신합니다.
    (v_issue_public_vs_gov_daily, v_issue_media_framing_summary,
     v_human_in_the_loop_audit, v_issue_geopolitical_risk_matrix)
    """
    views_sql_path = os.path.join(_SCRIPT_DIR, "create_views.sql")
    if not os.path.exists(views_sql_path):
        return

    cur = conn.cursor(buffered=True)
    with open(views_sql_path, "r", encoding="utf-8") as f:
        sql_text = f.read()

    created_count = 0
    for s in sql_text.split(";"):
        lines = [line for line in s.strip().splitlines() if not line.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt and not stmt.upper().startswith("USE"):
            try:
                cur.execute(stmt)
                created_count += 1
            except mysql.connector.Error as e:
                print(f"  ⚠ 뷰 생성 오류: {e}")
    conn.commit()
    cur.close()
    print(f"  ✓ 분석 뷰(Views) {created_count}개 생성/갱신 완료 (create_views.sql)")


def print_verification_queries(conn):
    """
    적재가 끝난 뒤, 실제로 JOIN/GROUP BY가 되는지 보여주는 샘플 쿼리 몇 개를
    바로 실행해서 출력합니다 (포트폴리오에서 SQL 스크린샷/설명 자료로 바로
    쓸 수 있게).
    """
    cur = conn.cursor()

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 1: 이슈별 최신 intensity Top 5")
    print("=" * 60)
    cur.execute("""
        SELECT issue, intensity, article_count, collected_date
        FROM issue_summary
        WHERE collected_date = (SELECT MAX(collected_date) FROM issue_summary)
        ORDER BY intensity DESC
        LIMIT 5
    """)
    for row in cur.fetchall():
        print(f"   {row[0]:<30} intensity={row[1]:.1f}  articles={row[2]:.0f}  ({row[3]})")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 2: 이슈별 정부 발표 매칭 건수 (JOIN)")
    print("=" * 60)
    cur.execute("""
        SELECT m.issue, COUNT(*) AS matched_count
        FROM issue_gov_match m
        JOIN gov_announcements g ON g.id = m.announcement_id
        GROUP BY m.issue
        ORDER BY matched_count DESC
    """)
    rows = cur.fetchall()
    if rows:
        for row in rows:
            print(f"   {row[0]:<30} {row[1]}건")
    else:
        print("   (아직 매칭된 정부 발표 없음 — gov_announcements_collector.py 실행 결과가 필요합니다)")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 3: intensity와 정부 발표 매칭 건수 비교 (대중 관심 vs 공식 반응)")
    print("=" * 60)
    cur.execute("""
        SELECT s.issue, s.intensity,
               COALESCE(g.matched_count, 0) AS gov_matches
        FROM issue_summary s
        LEFT JOIN (
            SELECT issue, COUNT(*) AS matched_count
            FROM issue_gov_match
            GROUP BY issue
        ) g ON g.issue = s.issue
        WHERE s.collected_date = (SELECT MAX(collected_date) FROM issue_summary)
        ORDER BY s.intensity DESC
        LIMIT 10
    """)
    for row in cur.fetchall():
        gap = "🔴 관심은 높은데 정부 발표 없음" if row[1] and row[1] > 50 and row[2] == 0 else ""
        print(f"   {row[0]:<30} intensity={row[1]:.1f}  gov_matches={row[2]}  {gap}")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 4: 정부 발표/뉴스 source_type별 수집 건수")
    print("=" * 60)
    cur.execute("""
        SELECT COALESCE(source_type, '(null)') AS source_type, COUNT(*) AS cnt
        FROM gov_announcements
        GROUP BY source_type
        ORDER BY cnt DESC
    """)
    for row in cur.fetchall():
        print(f"   {row[0]:<30} {row[1]}건")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 5: 톤 검수 로그(tone_review_log) 현황")
    print("=" * 60)
    cur.execute("""
        SELECT COALESCE(source_type, '(기타)') AS source_type,
               COUNT(*) AS total_articles,
               COUNT(CASE WHEN llm_label IS NOT NULL AND llm_label != '' THEN 1 END) AS llm_classified,
               COUNT(CASE WHEN human_label IS NOT NULL AND human_label != '' THEN 1 END) AS human_reviewed
        FROM tone_review_log
        GROUP BY source_type
    """)
    rows = cur.fetchall()
    if rows:
        for row in rows:
            print(f"   {row[0]:<20} 전체={row[1]}건, LLM분류={row[2]}건, 사람검수={row[3]}건")
    else:
        print("   (아직 tone_review_log에 데이터 없음)")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 6: 전문가 분석 추출(expert_analysis_extractions) 건수")
    print("=" * 60)
    cur.execute("SELECT COUNT(*) FROM expert_analysis_extractions")
    cnt = cur.fetchone()[0]
    print(f"   총 {cnt}건의 전문가 주장/전망 추출 데이터 적재됨")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 7: 지정학적 리스크 매트릭스 뷰 (v_issue_geopolitical_risk_matrix) Top 5")
    print("=" * 60)
    cur.execute("""
        SELECT attention_gap_rank, issue, public_intensity, total_gov_matches, diplomatic_status
        FROM v_issue_geopolitical_risk_matrix
        ORDER BY attention_gap_rank
        LIMIT 5
    """)
    for row in cur.fetchall():
        print(f"   [Rank {row[0]}] {row[1]:<25} intensity={row[2]:.1f} | gov={row[3]}건 | {row[4]}")

    print("\n" + "=" * 60)
    print("📊 검증 쿼리 8: ADR-001 모델 정확도 감사 뷰 (v_human_in_the_loop_audit)")
    print("=" * 60)
    cur.execute("""
        SELECT language, source_type, total_samples, human_reviewed_count,
               model_accuracy_pct, llm_over_critical_count
        FROM v_human_in_the_loop_audit
    """)
    for row in cur.fetchall():
        acc = f"{row[4]:.1f}%" if row[4] is not None else "검수 대기"
        print(f"   {row[0]}/{row[1]:<15} 전체={row[2]}건 | 검수완료={row[3]}건 | 정확도={acc} | 과잉비판오판={row[5]}건")

    cur.close()


def main():
    parser = argparse.ArgumentParser(description="흩어진 CSV/JSON 수집 결과를 MySQL로 통합")
    parser.parse_args()  # 지금은 옵션 없음 — 접속 정보는 .env에서 읽음

    print("\n" + "=" * 60)
    print("🗄  Building MySQL Database")
    print("=" * 60)
    print(f"접속: {MYSQL_USER}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}")

    try:
        ensure_database_exists()
        conn = get_connection()
    except mysql.connector.Error as e:
        if e.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("✗ MySQL 접속 실패: 계정/비밀번호를 확인하세요 (.env의 MYSQL_USER / MYSQL_PASSWORD).")
        else:
            print(f"✗ MySQL 접속 실패: {e}")
        print("  MySQL 서버가 켜져 있는지, .env에 MYSQL_HOST/PORT/USER/PASSWORD가 맞게 있는지 확인해주세요.")
        sys.exit(1)  # NOTE: 그냥 return하면 종료 코드가 0(성공)이 되어서, run_pipeline.py처럼
                     # 이 스크립트를 subprocess로 호출하는 쪽에서 실패를 못 알아챕니다.

    create_schema(conn)
    ensure_schema_migrations(conn)

    print("\n[적재 중]")
    load_issue_summary(conn)
    load_wikipedia_pageviews(conn)
    load_gov_announcements(conn)

    print("\n[자동 정리 — 중복/인코딩 깨짐]")
    dedupe_gov_announcements(conn)
    ensure_gov_link_unique(conn)

    load_fred_indicators(conn)
    load_sanctions(conn)
    load_imf_trade(conn)
    load_tone_review_logs(conn)
    load_expert_analysis_extractions(conn)

    print("\n[신규 데이터 자동 적재 — Polls, Reddit, News, Signal Gap, US Signals]")
    load_polls_data(conn)
    load_reddit_opinion(conn)
    load_news_data(conn)
    load_signal_gap(conn)
    load_us_signals(conn)
    load_us_gov_apis(conn)


    print("\n[분석 뷰(Views) 생성]")
    create_analytics_views(conn)

    print_verification_queries(conn)

    print("\n" + "=" * 60)
    print(f"✅ 완료 — MySQL DB '{MYSQL_DATABASE}'")
    print("   MySQL Workbench, DataGrip, 또는 PyCharm의 Database 도구창으로 연결해서")
    print("   직접 쿼리 날려보세요.")
    print("=" * 60)

    conn.close()


if __name__ == "__main__":
    main()

