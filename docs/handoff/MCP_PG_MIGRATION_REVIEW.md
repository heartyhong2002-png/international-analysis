# MCP MySQL → PostgreSQL 전환 검토안 (1페이지, 실행 안 함)

- **작성**: 세션 10 (AI 에이전트 인프라·운영), 2026-12-17
- **성격**: 검토 전용(Review-only). Docker/DB 설정 변경, MCP 서버 설치·교체, Hermes `config.yaml` 수정은 수행하지 않았다.
- **연계 문서**: `docs/current/DATABASE_SETUP.md` §3.3~§3.4 (세션 4가 12-17에 추가한 전환 검토안의 에이전트 인프라 측 보완)

## 1. 현황 (As-Is)

- **PC Hermes**: `%LOCALAPPDATA%\hermes\config.yaml`의 `mcp_servers.mysql`이 `uvx mysql_mcp_server`로 `localhost:3306`(MySQL 8.0.46, `international_analysis`)에 **`root` 계정(읽기+쓰기 권한)**으로 접속한다. 노출 도구는 3종: `mcp__mysql__execute_sql`, `mcp__mysql__get_schema_info`, `mcp__mysql__get_table_sample`. (Claude Desktop의 `international-analysis-mysql`도 동일 `uvx mysql_mcp_server` 사용.)
- **S20 Ultra Hermes**: 저장소 `config/hermes_edge/config.yaml`은 `platform_toolsets`가 `terminal`, `file`뿐이고 MCP 서버 등록이 없다. 모바일 관제는 MCP를 쓰지 않으므로, PC 게이트웨이가 "개발 시에만" 켜는 현재 운영 구조에서는 **PC 측 설정 1곳만 전환하면 된다**.
- **문제**: 2026-11-25 이후 운영 원천은 Docker PG16(`intl_postgres`, 5432)인데 MySQL MCP는 폴 fallback(MySQL)만 읽는다. 신규 수집·점수 run이 PG에만 쌓이면 모바일/에이전트 브리핑이 구형 데이터를 최신으로 오인할 수 있다.

## 2. MySQL MCP 조회 뷰 ↔ PG 이관 대조표

저장소 DDL(`scripts/db/create_views.sql` vs `scripts/db/postgres_schema.sql`)과 `scripts/db/migrate_mysql_to_postgres.py`의 `VIEWS` 목록(14개)을 오프라인 스크립트로 대조한 결과, **뷰명 14/14 및 외부 SELECT 컬럼명·순서가 100% 일치**한다(`match=True` 14건). 라이브 PG 행 수 재확인은 Docker Desktop 미기동으로 이번에는 생략했다.

| 뷰 이름 | 주요 용도 (에이전트/대시보드) | 컬럼 수 (MySQL/PG) | DDL 대조 | 전환 시 주의점 |
| --- | --- | --- | --- | --- |
| `v_dashboard_current_alerts` | 현재 활성 경보 브리핑 (핵심) | 19 / 19 | 일치 | 운영 경보 1건(`held_for_review`) 기준 대조 필수 |
| `v_alert_evidence_trace` | 경보 근거·인용문 추적 | 24 / 24 | 일치 | 없음 |
| `v_alert_validation_summary` | 검증·톤검수 요약, KPI | 14 / 14 | 일치 | **PG 14행 vs MySQL 13행**(`issue_key` 대소문자 구분) |
| `v_signal_gap_trend` | 신호 괴리 추이 | 13 / 13 | 일치 | 없음 |
| `v_signal_attention_gap` | 관심도 대비 공식 발표 공백 | 6 / 6 | 일치 | 없음 |
| `v_signal_tone_gap` | 공식 vs 독립 언론 톤 차이 | 8 / 8 | 일치 | PG 전용 `safe_rfc2822_date()` 헬퍼가 스키마에 포함됨 |
| `v_human_in_the_loop_audit` | 톤 분류 사람 검수 표본 | 11 / 11 | 일치 | `ROUND(...::numeric, 0)` PG 캐스트 적용됨 |
| `v_issue_geopolitical_risk_matrix` | 이슈별 지정학 리스크 종합 | 11 / 11 | 일치 | 없음 |
| `v_issue_media_framing_summary` | 언론 프레이밍 요약 | 10 / 10 | 일치 | 없음 |
| `v_issue_public_vs_gov_daily` | 일별 여론 vs 정부 발표 | 10 / 10 | 일치 | 없음 |
| `v_chokepoint_supply_chain_radar` | 해협·공급망 레이더 | 12 / 12 | 일치 | 없음 |
| `v_cross_verified_events_summary` | 교차검증 사건 요약 | 15 / 15 | 일치 | 없음 |
| `v_regression_test_fixture_alerts` | TEST fixture 경보 (회귀용) | 9 / 9 | 일치 | 운영 조회 시 fixture 누출 0건 확인 |
| `v_regression_test_fixture_evidence` | TEST fixture 근거 (회귀용) | 10 / 10 | 일치 | 동일 |

## 3. 전환 시 깨질 수 있는 경로

1. **도구 이름·시그니처 변경**: PG MCP(`uvx postgres-mcp` 등)는 도구명이 `mcp__mysql_*`와 달라지고 스키마 introspection 도구 유무·read-only 모드가 다를 수 있다(미설치·미검증). 도구명을 언급하는 `AGENTS.md` §3, `docs/current/AI_AGENT_SESSION_PROMPT.md` §3-2·§4, Hermes `SOUL.md` 3항의 동시 갱신이 필요하다.
2. **MySQL 전용 SQL 방언**: 에이전트가 `execute_sql`로 작성하는 임의 쿼리 중 `IFNULL()`, `information_schema ... TABLE_SCHEMA = DATABASE()`, `COLLATE utf8mb4_bin`, `LIKE ... ESCAPE '\\'`, `JSON_EXTRACT`/`JSON_UNQUOTE`, `DATE_FORMAT()`은 PG에서 실패한다(대응: `COALESCE()`, `current_schema()`, `COLLATE "C"`, `ESCAPE '!'`, `::jsonb ->>`, `TO_CHAR()`). psycopg3 사용 MCP는 파라미터가 있는 쿼리의 `%`를 `%%`로 요구한다.
3. **결과값 미묘한 불일치**: PG `CHAR(36)`은 후행 공백을 유지하므로 비교 전 `TRIM()`이 필요하고, 대소문자 구분 collation 때문에 `Taiwan_Strait`/`taiwan_strait`가 분리 집계된다(`v_alert_validation_summary` 14행 vs 13행).
4. **쓰기 권한 노출**: 현재 MySQL MCP는 `root`라 DDL/DML이 가능하다. PG 전환 시 읽기 전용 롤(`SELECT`만 부여, `default_transaction_read_only=on`)을 함께 두지 않으면 MCP가 `EVIDENCE_WRITER_CONTRACT.md`의 append-only·검증 게이트를 우회할 수 있다.
5. **Docker 미기동 시 연결 단절**: MCP에는 `db_conn.py`의 MySQL 자동 폴 fallback이 없다. Docker Desktop이 꺼져 있으면 PG MCP 조회가 실패한다(12-17 점검 시점의 PC도 Docker 미기동 상태).
6. **평문 비밀번호 기본값 잔재**: `db_conn.py`는 12-14에 기본 비밀번호를 제거했지만 `scripts/db/migrate_mysql_to_postgres.py:122`에 `POSTGRES_PASSWORD` 평문 기본값이 남아 있다(전환 작업 시 세션 4와 함께 제거 권장).

## 4. 권장안 및 승인 후 절차 (실행 보류)

- **권장**: PG 전용 읽기 전용 MCP 1개로 교체. 전환 직후 1~2주간은 MySQL MCP를 `mysql_legacy`로 병기해 Docker 미기동 시에만 쓰고 이후 제거한다.
- **절차**: ① PG 읽기 전용 롤 생성 및 비밀번호는 `.env`/로컬 설정에만 보관 ② Hermes `config.yaml`에 PG MCP 추가 후 `v_dashboard_current_alerts`(1건)·`v_alert_validation_summary`(14행)·스키마 조회 동등성 대조 ③ MySQL MCP 제거 및 `AGENTS.md` §3·`AI_AGENT_SESSION_PROMPT.md` §3-2·`SOUL.md` 갱신 ④ Docker 미기동 시 `docker ps` → `docker compose up -d postgres` 안내 문구 추가.
