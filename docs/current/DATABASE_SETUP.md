# 데이터베이스(PostgreSQL 16 + pgvector / MySQL) 통합 및 조기경보 증거 계층 — 작업 요약

> **현재 원천 (2026-11-30 업데이트)**: 증거 계층의 운영 원천은 **Docker PostgreSQL 16 +
> `pgvector 0.8.0`** (`localhost:5432`, 컨테이너 `intl_postgres`, DB `international_analysis`,
> 39테이블·14뷰)입니다. 2026-11-25에 MySQL 31테이블(12,592건)·14뷰가 전량 이관됐고
> (불일치 0건), 신규 8개 데이터셋(+937건)이 JSONB+GIN으로 추가 적재됐습니다.
> 로컬 MySQL 8.0.46(`localhost:3306`)은 **폴백/레거시**로 남아 있으며 같은 이름의 스키마를
> 갖고 있으므로, 어느 쪽을 보는지 명시하지 않으면 결과가 달라집니다.
>
> 접속은 `scripts/db/db_conn.py`가 담당하고 `.env`의 `DB_BACKEND`(기본 `postgres`)로
> 선택합니다. 증거 계층 스크립트(`evidence_writer.py`, `load_validation_audit.py`,
> `manage_test_fixtures.py`, `check_evidence_layer.py`)는 이 커넥터를 경유하며
> `--backend postgres|mysql`로 대상을 강제할 수 있습니다.
>
> **역할**: 이 DB는 단순 CSV 통합 저장소가 아니라, 조기경보의 근거·점수 산출·경보 이력·
> 사람 검수 결과를 보존하는 증거 계층입니다. 대시보드는 원천 테이블을 임의로 조합해
> 경보를 만들지 않고 아래의 조기경보 뷰만 읽습니다. 입력 규격은
> `docs/current/EVIDENCE_WRITER_CONTRACT.md`(evidence-contract-v1)가 소유합니다.
> 이 문서의 초기 "포트폴리오" 설명은 배경 기록이며 현재 방향은 `PROJECT_CONTEXT.md`와
> `docs/current/VALIDATION_PLAN.md`를 우선합니다.

다른 채팅으로 이어서 작업할 때 참고용 문서. "국제정세 분석" 프로젝트에서 흩어진 CSV/JSON
수집 결과를 MySQL로 통합한 작업 전체를 정리했습니다.

## 1. 왜 이 작업을 했나

포트폴리오 관점에서 SQL/DB 다루는 능력을 보여주기 위해, 그동안 `data/issues/`,
`data/gov_announcements/`에 CSV/JSON으로 흩어져 있던 수집 결과를 정규화된 MySQL DB로
통합했습니다. JOIN/GROUP BY가 실제로 되는 쿼리를 만들어서 이력서/면접 자료로 쓸 수 있게
하는 게 목적입니다.

## 2. 관련 스크립트 (전부 `scripts/` 폴더 안)

| 파일 | 역할 |
|---|---|
| `issue_data_collector.py` | Wikipedia 관심도 + FRED 경제지표 + 제재 데이터 + IMF 무역 수집 |
| `gov_announcements_collector.py` | 한국 외교부(RSS) + 미국 국무부(RSS) 정부 발표 수집, 이슈별 키워드 매칭 |
| `build_database.py` | 위 두 스크립트가 만든 CSV/JSON을 읽어서 MySQL로 적재 |
| `run_pipeline.py` | 위 세 개를 순서대로 한 번에 실행하는 오케스트레이터 |

### `run_pipeline.py` 사용법

```
python scripts\run_pipeline.py                # 전체 파이프라인 (수집 + DB 적재)
python scripts\run_pipeline.py --resume        # Wikipedia 수집만 --resume 모드로
python scripts\run_pipeline.py --skip-gov      # 정부 발표 재수집 생략
python scripts\run_pipeline.py --only-db       # 수집 생략, build_database.py만 실행
```

## 3. 서버 설치 상태 (PostgreSQL 원천 / MySQL 폴백)

### 3.1 PostgreSQL 16 + pgvector (원천, 2026-11-25~)

- Docker 컨테이너 `intl_postgres` (이미지 `pgvector/pgvector:0.8.0-pg16`), `0.0.0.0:5432->5432`.
  실측 버전 `PostgreSQL 16.10 (Debian 16.10-1.pgdg12+1)`, 접속 사용자 `intl_admin`.
- 기동: `docker compose up -d postgres` (`docker-compose.yml`). **Docker Desktop이 꺼져 있으면
  5432 리스너 자체가 없어 접속 실패**하는데, 이는 스크립트 결함이 아니라 컨테이너 미기동이다.
  작업 전 `docker ps`와 `netstat -ano | findstr :5432`로 먼저 확인한다.
- 스키마/뷰 정의: `scripts/db/postgres_schema.sql` (테이블+뷰+`set_updated_at()` 등 헬퍼 함수).
  `$$ ... $$` 함수 본문을 담고 있으므로 **`;`로 잘라 실행하면 안 되고 파일 전체를 한 번에**
  실행해야 한다. 신규 테이블은 `scripts/db/postgres_new_tables.sql`.
- 이관/적재: `scripts/db/migrate_mysql_to_postgres.py`, `scripts/db/load_new_datasets_to_postgres.py`.

### 3.2 MySQL 8.0 (폴백/레거시)

- 로컬 컴퓨터(Windows)에 **MySQL Server 8.0과 8.4가 둘 다 설치**되어 있음 (`C:\Program Files\MySQL\`
  아래 두 폴더 다 존재). 2026-11-30 실측으로 **3306에서 응답하는 것은 8.0.46**
  (`datadir = C:\ProgramData\MySQL\MySQL Server 8.0\Data\`, hostname `DESKTOP-SVFBH30`,
  `root@localhost`, 45테이블·14뷰)이다.
- `mysql.exe` (CLI 클라이언트)가 PATH에 등록 안 되어 있었음 → 사용자가 직접 시스템
  환경변수에 추가함. PowerShell/CMD를 새로 열어야 반영됨 (VS Code는 완전히 껐다 켜야 함).
- MySQL Workbench도 설치되어 있음. **스키마 목록이 자동 새로고침 안 되니, 새 DB 만들고 나면
  Workbench의 새로고침 아이콘을 눌러야 보임.**
- MySQL 전용 부트스트랩은 `scripts/db/build_database.py` + `scripts/db/create_views.sql`이다.
  PG 쪽 정의(`postgres_schema.sql`)와 **쌍으로 관리**해야 하며, 한쪽만 바꾸면 드리프트가
  생긴다(`check_evidence_layer.py`가 백엔드별 선언 파일과 라이브 뷰를 비교해 경고한다).

### 3.3 두 백엔드의 방언 차이 (증거 계층 코드에서 흡수함)

| 항목 | MySQL | PostgreSQL | 대응 |
| --- | --- | --- | --- |
| `CHAR(n)` 조회 값 | 후행 공백 제거 | **패딩 유지** | Python 쪽에서 `.strip()` (`check_evidence_layer._clean`, `status_report`) |
| collation | `utf8mb4_unicode_ci`(대소문자 무시) | 기본 collation은 **대소문자 구분** | `issue_key`는 바이트 단위로 동일해야 조인된다. 표기 변형은 `check_evidence_layer.py`가 경고 |
| 리터럴 `%` | 파라미터 있을 때 `%%` | 파라미터 있을 때 `%%` (없으면 `%`) | 양쪽 동일 규칙 준수 |
| `LIKE` 이스케이프 | `'TEST\\_%' ESCAPE '\\'` | `'TEST\_%' ESCAPE '\'` | **`'TEST!_%' ESCAPE '!'`로 통일** (백엔드 무관) |
| INSERT 후 id | `cursor.lastrowid` | `RETURNING id` | `evidence_writer.insert_returning_id()` |
| JSON 컬럼 | 문자열 그대로 | `jsonb`은 `::jsonb` 캐스트 | `evidence_writer.json_cast()` |
| `IFNULL` | 지원 | 미지원 | `COALESCE` 사용 |
| `information_schema` 스키마 조건 | `TABLE_SCHEMA = DATABASE()` | `table_schema = current_schema()` | `evidence_writer.schema_filter()` |
| 이진 비교 collation | `COLLATE utf8mb4_bin` | `COLLATE "C"` | `evidence_writer.binary_collate()` |
| `GROUP BY` 엄격도 | `ONLY_FULL_GROUP_BY` | 항상 엄격 | 집계 뷰는 비집계 컬럼을 `GROUP BY`에 포함하거나 `MAX()`로 감싼다 |

### 3.4 MCP 서버 MySQL → PostgreSQL 전환 검토안 (2026-12-17, 실전환은 별도 승인)

**현황과 문제점**
- Hermes Agent(`%LOCALAPPDATA%\hermes\config.yaml`)와 Claude Desktop(`claude_desktop_config.json`의 `international-analysis-mysql`)은 `uvx mysql_mcp_server`로 MySQL(`localhost:3306`)에 연결한다(`AGENTS.md` §3, `AI_AGENT_SESSION_PROMPT.md` §3-2).
- 2026-11-25 이후 운영 원천은 PG16이며, 12-17 검증 CSV 28건 적재 후 `alert_validation_audit`도 PG·MySQL 모두 37행으로 맞췄지만 `v_alert_validation_summary`는 collation 차이로 PG 14행 / MySQL 13행이다. 신규 수집·점수 run이 PG에만 쌓이면 MCP(MySQL) 응답은 점점 더 오래된 상태가 된다.
- 반대로 Docker Desktop이 꺼져 있으면 PG MCP는 접속할 수 없다(`db_conn.py`의 MySQL 자동 fallback을 MCP가 그대로 제공하지 않음).

**선택지 비교**
1. **PG 전용 MCP로 교체 (`uvx postgres-mcp` 등 + 읽기 전용 계정)** — 권장.
   - 장점: 원천 DB를 직접 조회해 드리프트가 없고, PG 방언(`JSONB`, `::jsonb`, CTE/Window)을 그대로 쓸 수 있다.
   - 조건: 별도 읽기 전용 롤(`SELECT`만 부여, `default_transaction_read_only=on`)로 증거 계층 append-only 규칙을 DB 권한으로 강제해야 한다. 도구명이 `mcp_mysql_*`에서 바뀌므로 `AGENTS.md` §3, `AI_AGENT_SESSION_PROMPT.md` §3-2, Hermes `SOUL.md`의 도구 안내를 함께 고쳐야 한다.
   - 단점: Docker Desktop 미기동 시 MCP 조회가 실패한다(대시보드는 `db_conn` fallback으로 MySQL을 읽음).
2. **PG·MySQL MCP 병기 (PG 기본 + MySQL 레거시 보조)** — 전환 초기 1~2주 검증용.
   - 장점: PG 컨테이너가 꺼졌을 때 MySQL로 확인 가능. 단점: 도구가 6종으로 늘어 모델이 어느 쪽을 읽을지 혼동할 수 있어, 서버명에 `primary`/`legacy`를 명시하고 검증 후 MySQL 쪽은 제거하는 편이 낫다.
3. **현상 유지 (MySQL MCP)** — 비권장. Hermes 모바일 관제가 구형 fallback 데이터를 최신으로 오인할 위험이 있다.

**권장 전환 절차 (승인 시)**
1. PG에 MCP 전용 읽기 전용 롤 생성 및 비밀번호를 `.env`/로컬 MCP 설정에만 저장.
2. Hermes `config.yaml`에 PG MCP를 먼저 추가하고 `v_dashboard_current_alerts`·`check_evidence_layer`와 동일 행 수(운영 경보 1건, 검증 요약 14행)를 반환하는지 대조.
3. 정상 확인 후 MySQL MCP 항목 제거, `AGENTS.md` §3·`AI_AGENT_SESSION_PROMPT.md` §3-2·§4 체크리스트를 PG 기준으로 갱신하고 컨테이너 미기동 시 안내 문구 추가.

## 4. `.env` 설정

`scripts/db/db_conn.py`와 `build_database.py`는 `python-dotenv`로 프로젝트 루트의 `.env`를
읽습니다. 2026-11-25 PG 전환으로 키가 11개로 늘었습니다:

```
DB_BACKEND=postgres                  # postgres(기본) | mysql — db_conn이 접속 시점에 읽음
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=intl_admin
POSTGRES_PASSWORD=<컨테이너 비밀번호>  # 실제 값은 .env 파일에만 (git 추적 안 됨)
POSTGRES_DATABASE=international_analysis
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=<로컬 root 비밀번호>
MYSQL_DATABASE=international_analysis
```

- 실제 비밀번호 문자열은 이 문서에 적지 않습니다 — `DATABASE_SETUP.md`는 커밋 대상이라
  평문 비밀번호가 git 이력에 남기 때문입니다. 값은 `.env`에만 두고, `.env`는 `.gitignore`에
  등록되어 있습니다 (추적 안 됨 확인 완료).
- `db_conn.py`의 `_connect_postgres()`는 `POSTGRES_PASSWORD` 기본값을 빈 문자열로 두므로
  **`.env`에 `POSTGRES_PASSWORD`가 반드시 있어야** 합니다(2026-12-14 평문 기본값 제거).
- `DB_BACKEND=postgres`인데 컨테이너가 꺼져 있으면 `db_conn.get_connection()`은
  **자동으로 MySQL로 폴백**합니다(`fallback=True`). 폴백된 상태에서 쓰면 MySQL에만
  기록되므로, 증거 계층 스크립트는 결과를 출력할 때 `backend`를 함께 찍습니다.
  의도한 대상을 강제하려면 `--backend postgres`를 쓰세요.
- **git worktree 체크아웃에는 `.env`가 없습니다.** worktree에서 DB 스크립트를 돌리려면
  메인 저장소의 `.env`를 worktree 루트로 복사해야 하고, 메인 쪽이 갱신되면 사본도
  다시 복사해야 합니다(추적 파일이 아니라 조용히 낡습니다).
- Claude Desktop MCP 연동 시에도 같은 값들을
  `%APPDATA%\Claude\claude_desktop_config.json`의 `international-analysis-mysql` 서버
  `env` 블록에 넣습니다.

(MySQL DB 자체는 없어도 `build_database.py`가 `CREATE DATABASE IF NOT EXISTS`로 자동 생성함.
PG는 `docker compose up -d postgres`가 볼륨과 함께 DB를 만듦)

필요 패키지 (프로젝트가 실제로 쓰는 파이썬 인터프리터 기준으로 설치 필요):
```
pip install mysql-connector-python psycopg python-dotenv
```

## 5. DB 스키마 (`international_analysis`)

### 5.0 조기경보 증거 계층 (필수)

원천 수집 데이터는 경보 판단과 분리합니다. 점수 계산기(추후 구현)가 아래 인터페이스에
기록하면, 같은 경보를 나중에 재현하고 오탐·미탐을 감사할 수 있습니다. 수집기와 대시보드는
이 스키마를 직접 구현하지 않아도 됩니다.

| 테이블 | 한 행의 의미 | 보존 원칙 |
|---|---|---|
| `scoring_runs` | 한 번의 점수 계산 실행과 규칙/설정 버전 | 실행마다 추가 |
| `risk_signal_scores` | 실행·이슈·신호 구성요소별 원시값/가중치/기여도 | 기존 행 덮어쓰기 금지 |
| `signal_gap_snapshots` | 이슈·실행 시점의 공식·독립·대중·시장 신호 괴리 | 실행마다 추가 |
| `alert_events` | Alert Level의 발생·변경·해제 이벤트 | append-only |
| `alert_event_evidence` | 경보와 점수/원천 문서/인용문의 연결 | 경보별 근거를 모두 연결 |
| `alert_validation_audit` | 사람 검수·백테스트의 확정/오탐/미탐/근거부족 판정 | `alert_event_id` 없이 미탐도 기록 가능 |
| `data_quality_audit` | 중복·인코딩 정리의 대상, 사유, 백업 경로 | 삭제 전후 모두 감사 |

`risk_signal_scores`의 `signal_family`는 `official`, `independent`, `public`,
`market`, `trade`, `llm`처럼 출처 계층을, `metric_name`은 실제 측정값을 표현합니다.
`alert_level`과 `verdict`는 자유 텍스트가 아니라 아래 어휘로 통일합니다.

```
alert_level: WATCH | WARNING | CRITICAL
lifecycle_status: active | resolved | superseded | held_for_review
event_type: raised | level_changed | resolved | superseded
verdict: confirmed | false_alarm | missed_signal | insufficient_evidence | pending_review
```

새 조기경보 테이블의 모든 시각은 UTC `DATETIME`입니다. 기존 원천 테이블의 문자열 날짜는
호환성을 위해 유지하되, 신규 설계에 복제하지 않습니다.

### 5.0.1 점수 계산기용 DB 쓰기 계약

1. `scoring_runs`에 `run_key`, `scoring_version`, `config_hash`, 분석 기간을 먼저 기록한다.
2. 같은 `scoring_run_id`에 이슈별 `risk_signal_scores` 구성요소와
   `signal_gap_snapshots`를 기록한다.
3. Alert Level 변화가 실제로 결정된 경우에만 `alert_events`를 추가하고,
   그 경보를 만든 문서·인용문·점수 행을 `alert_event_evidence`로 연결한다.
4. 사람 검수나 과거 사례 백테스트 후 `alert_validation_audit`에 판정을 추가한다.

점수 산정식과 임계값은 `scoring_version`/`config_hash`로 식별합니다. SQL 뷰에 임계값을
고정하지 않습니다. `REPLACE INTO`는 기존 행을 삭제 후 재삽입하므로 이 증거 계층에는
사용하지 않습니다.

**구현 (2026-10-28, 계약 확정 2026-11-23, PG/MySQL 이중 백엔드 2026-11-30)**: 트랜잭션
writer는 `scripts/db/evidence_writer.py`다. 같은 `run_key`가 있으면 실패하고 전체를
롤백한다. 입력 필드·어휘·근거 요건의 규격은
**`docs/current/EVIDENCE_WRITER_CONTRACT.md` (evidence-contract-v1)** 가 소유한다.
검증 CSV 적재는 `scripts/db/load_validation_audit.py`(원본 CSV 비수정), TEST fixture
생성·검증·정리는 `scripts/db/manage_test_fixtures.py`이며, 삭제는 `--execute`와
`data_quality_audit` 기록 뒤에만 수행한다. 네 스크립트 모두 `scripts/db/db_conn.py`
경유로 접속하므로 `.env`의 `DB_BACKEND`(기본 `postgres`)를 따르고, 방언 차이는
`evidence_writer`의 헬퍼(`insert_returning_id`, `json_cast`, `schema_filter`,
`binary_collate`)가 흡수한다(§3.3 표 참조).

```bash
# payload 검사만 (DB 접속 없음 — 분석·LLM 세션 CI에서 먼저 돌린다)
python scripts/db/evidence_writer.py --emit-sample > run.json
python scripts/db/evidence_writer.py --payload run.json --validate-only
python scripts/db/evidence_writer.py --payload run.json --dry-run --backend postgres
# 사람 검수 완료 행(§10.4.7 게이트 통과분)까지 포함해 검수 이력 적재
python scripts/db/load_validation_audit.py --sources backtest,review,pending,error --dry-run --backend postgres
python scripts/db/load_validation_audit.py --sources backtest,review,pending,error --dry-run --backend mysql
# fixture 관리 + 증거 계층 읽기 전용 점검(exit code로 경고 알림)
python scripts/db/manage_test_fixtures.py status --backend postgres
python scripts/db/manage_test_fixtures.py verify --backend postgres
python scripts/db/check_evidence_layer.py --backend postgres --json
python scripts/db/check_evidence_layer.py --backend mysql --json   # 양쪽 드리프트 비교
# 회귀 테스트 (e2e는 백엔드별 스크래치 DB를 만들고 지운다 — 운영 DB 미사용)
python tests/test_evidence_contract.py
python tests/test_evidence_writer_e2e.py                 # postgres + mysql 둘 다
python tests/test_evidence_writer_e2e.py postgres        # 한쪽만
```

**쓰기 대상 주의**: `DB_BACKEND=postgres`여도 컨테이너가 꺼져 있으면 MySQL로 폴백된다.
폴백 상태에서 쓴 증거는 PG로 흘러가지 않으므로, 쓰기 후에는 결과 dict·CLI 출력의 `backend` 필드(`backend=...`)와
`check_evidence_layer.py`의 `backend=` 헤더로 실제 대상을 확인한다.
또한 `append_validation_audits`는 `source_key` 도입 전에 적재된 `source_key IS NULL` 행도
필드 일치로 중복을 걸러 재적재 시 이중 INSERT를 막는다(2026-12-14).

계약이 DB에 닿기 전에 거부하는 것: 36자를 넘는 `run_key`, `sha256:` 접두사가 붙은
`config_hash`(CHAR(64)에서 잘림), payload에 없는 `risk_score_ref`/`alert_local_key` 참조,
알 수 없는 필드명, 근거 행이 0개인 경보, `source_url`이나 `evidence_quote`가 없는 경보,
**서로 다른 출처 2개 없는 `CRITICAL`**(단일 출처 확정 금지), payload 내 중복 `source_key`.
멱등성은 `alert_validation_audit.source_key`(UNIQUE)로 보장하며 옛 스키마에서는
`--ensure-schema`로 컬럼을 추가하고, 없으면 필드 비교로 강등된 뒤
`idempotency=field_match`로 보고한다. 커밋 이후 공식 뷰 조회가 실패해도 쓰기는
성공한 것이므로 결과는 `committed=true` + `views_error`로 돌아온다.

공식 뷰 4개는 `TEST_*` 이슈·`test-fixture-v1`·`TEST-FIXTURE%` run·`fixture_review`를
운영 성과 집계에서 제외한다. fixture 회귀는 베이스 테이블로 확인한다.

### 5.0.2 대시보드 읽기 계약

| 뷰 | 화면 용도 |
|---|---|
| `v_dashboard_current_alerts` | 이슈별 최신 점수, 경보 단계, 근거 수, 신호 괴리, 검수 필요 상태 |
| `v_alert_evidence_trace` | 선택한 경보의 원천 링크, 인용문, 점수 구성요소 추적 |
| `v_signal_gap_trend` | 공식·독립·대중·시장 신호 괴리의 시계열 |
| `v_alert_validation_summary` | Alert Precision, 오탐·미탐·근거부족·검수 현황 |

기존 `v_issue_geopolitical_risk_matrix`는 대중 관심도와 정부 발표의 **보조 진단**으로
계속 유지합니다. 이 뷰는 임계값이 SQL에 고정되고 서로 다른 수집 시점의 값을 비교하므로,
정식 Alert Level을 생성하는 용도로 쓰지 않습니다.

`v_alert_validation_summary`는 2026-11-23부터 판정 범위를 분리 노출합니다.
`audit_scope = 'alert_linked'`는 실제 경보에 연결된 판정, `'advisory_history'`는
경보 없이 들어온 백테스트·톤검수 행입니다. `alert_precision_pct` 분모는
**alert_linked 중 `confirmed`/`false_alarm` 완료 판정만** 사용하므로 백테스트 행으로
100%가 만들어지지 않습니다. 화면 KPI는 `official_kpi_eligible = 1`인 행만 쓰세요
(`VALIDATION_PLAN` §10.4.6의 "tev1 10건을 Human acceptance로 보고 금지" 대응).

공식 뷰의 실제 운영 행 여부는 `python scripts/db/check_evidence_layer.py`가
run 인벤토리·뷰 행 수·신선도·fixture 누출·스키마 드리프트·`issue_key` 표기 충돌까지
한 번에 보고합니다(경고 있으면 exit 1). `--backend`로 대상을 고를 수 있고, 출력 헤더의
`backend=`로 실제로 어디를 봤는지 확인하세요.

**2026-11-30 양쪽 백엔드 실측**: 두 서버 모두 운영 `scoring_runs` 1건
(`RS-20261027143228-3f787bb6`, 이슈 1개 `RSS_RUSSIA` / CRITICAL / `held_for_review`),
`v_dashboard_current_alerts` 1행, `v_alert_evidence_trace` 6행, `v_signal_gap_trend` 1행.
**실행 시각이 807시간(약 34일) 전**이라 대시보드는 Alert Level보다 먼저 `scored_at`을
데이터 기준 시각으로 표시해야 합니다.

차이 한 가지: `v_alert_validation_summary`는 **PG 6행 / MySQL 5행**입니다. PG는 collation이
대소문자를 구분해 `Taiwan_Strait`(톤검수)와 `taiwan_strait`(백테스트)를 다른 그룹으로
세는 반면, MySQL의 `utf8mb4_unicode_ci`는 하나로 합칩니다. 즉 **PG에서는 `issue_key`가
바이트 단위로 일치해야 조인·집계가 붙습니다.** 표기 통일이 되기 전까지 대시보드는
이 뷰의 행 수를 이슈 개수로 해석하지 마세요(`check_evidence_layer.py`가
`issue_key 표기 변형` 경고로 이 쌍을 보고합니다).

### 5.1 기본 테이블 (10개)

| 테이블 | Primary/Unique Key | 비고 |
|---|---|---|
| `issue_summary` | (issue, collected_date) | 이슈별 intensity/article_count. 날짜별로 누적됨 |
| `wikipedia_pageviews` | (issue, keyword, date) | 위키백과 일별 조회수 (30일치 시계열) |
| `gov_announcements` | id (AUTO_INCREMENT), UNIQUE(link(768)) | 외교부/국무부 발표문 원문 (`source_type` 컬럼 포함) |
| `issue_gov_match` | (announcement_id, issue) | gov_announcements ↔ issue 다대다 매칭 테이블 |
| `official_statement_extractions` | id (AUTO_INCREMENT), FK(announcement_id) | LLM이 정부 발표문에서 추출한 핵심 주장 및 정책 액션 |
| `tone_review_log` | id (AUTO_INCREMENT), UNIQUE(article_id, issue_ids) | ADR-001 3단계 휴먼인더루프 톤/감성 검수 로그 (206+건) |
| `expert_analysis_extractions` | id (AUTO_INCREMENT), UNIQUE(article_id) | 싱크탱크/전문가 칼럼에서 추출한 전망 및 스탠스 데이터 |
| `fred_indicators` | (indicator, date) | WTI 유가, 환율, 금리 등 거시경제 지표 |
| `sanctions` | (country, collected_date) | OpenSanctions 제재 건수 통계 |
| `imf_trade` | (pair, year, flow, collected_date) | 국가쌍 수출입 무역 데이터 |
| `analysis_reports` | (report_type, issue_key, collected_date) | 생성된 정세 분석 리포트 전문(LONGTEXT) 및 데스크톱 저장 경로 |

모든 테이블에 `collected_date`(수집 시점)와 `source_file`(또는 `file_path`)이 있어서 이력
추적이 가능합니다. `REPLACE INTO`/`INSERT IGNORE` + 위 키 제약으로, 스크립트를 여러 번
실행해도 중복이 쌓이지 않습니다(멱등성).

> **💡 보고서 자동 저장 위치**:
> - 분석보고서 폴더: `C:\Users\홍준기\Desktop\international-analysis\분석보고서`
> - 프로젝트 내: `reports/issues/` 및 `reports/`
> - DB: `international_analysis.analysis_reports` 테이블에 마크다운 전문 및 메타데이터 자동 적재 (`scripts/db/report_db_saver.py`)

---

### 5.2 포트폴리오용 4대 고급 분석 뷰 (`scripts/db/create_views.sql`)

면접 및 포트폴리오에서 **고급 SQL(Window 함수, CTE, 피벗 조건부 집계)** 역량을 증명하기 위해
구축된 분석 뷰입니다:

1. **`v_issue_public_vs_gov_daily` (대중 관심도 7일 이동평균 & 외교 대응 시차 뷰)**
   - **기법**: `AVG() OVER (ROWS 6 PRECEDING)` (7일 이동평균), `LAG()` (전일 대비 증감율 DoD %)
   - **용도**: 대중의 검색량 급증과 정부의 공식 발표 간의 시계열적 반응 시차(Lag) 분석

2. **`v_issue_media_framing_summary` (언론 성향별 프레이밍 & 톤 분석 뷰)**
   - **기법**: `CASE WHEN` 피벗 조건부 집계, 톤별 비율(%) 정규화
   - **용도**: 동일 이슈에 대한 매체 유형(뉴스 vs 현지언론 vs 국영매체) 및 성향(Left, Center, Right)별 보도 톤 비교

3. **`v_human_in_the_loop_audit` (ADR-001 모델 품질 및 정확도 감사 뷰)**
   - **기법**: 혼동 행렬(Confusion Matrix) 집계, 검수 커버리지 % 및 모델 정확도(Agreement Rate %) 산출
   - **용도**: LLM 1차 라벨과 사람 2차 검수 간 일치율 측정 및 과잉비판(Over-critical) 오분류 모니터링

4. **`v_issue_geopolitical_risk_matrix` (지정학적 리스크 매트릭스 & 외교 사각지대 뷰)**
   - **기법**: 다중 CTE(`WITH`), Window 순위 함수 `DENSE_RANK() OVER (ORDER BY intensity DESC, total_gov ASC)`
   - **용도**: 대중 관심도(`intensity`)는 최상위인데 정부 발표가 전무한 사각지대 이슈(`CRITICAL_GAP`) 자동 탐지

---

### 5.3 포트폴리오/면접 추천 대표 쿼리 (Top 4)

```sql
-- 1. 외교적 사각지대(관심 극대 / 정부 발표 전무) 이슈 Top 5
SELECT attention_gap_rank, issue, public_intensity, total_gov_matches, diplomatic_status
FROM v_issue_geopolitical_risk_matrix
ORDER BY attention_gap_rank LIMIT 5;

-- 2. ADR-001 LLM 모델 분류 정확도 및 인간 검수율
SELECT language, source_type, total_samples, human_reviewed_count,
       review_coverage_pct, model_accuracy_pct, llm_over_critical_count
FROM v_human_in_the_loop_audit;

-- 3. 특정 이슈에 대한 매체 성향별(Left/Center/Right) 비판적 보도 비중
SELECT issue, source_type, outlet_bias, total_articles, critical_pct
FROM v_issue_media_framing_summary
WHERE issue = 'Trump_Economy'
ORDER BY total_articles DESC;

-- 4. 특정 이슈의 일별 대중 관심도 7일 이동평균 및 정부 개입 여부
SELECT issue, date, total_pageviews, pageviews_7d_ma, dod_growth_pct, gov_reaction_flag
FROM v_issue_public_vs_gov_daily
WHERE issue = 'Israel_Palestine' AND date >= '2026-09-01'
ORDER BY date DESC;
```

`build_database.py`를 실행하면 데이터 적재 후 위 뷰들을 자동 생성(`create_views.sql`)하고,
검증 쿼리 결과를 콘솔에 자동으로 출력합니다.

## 6. 이번 작업 중 실제로 발견/수정한 버그 (중요 — 재발 방지용 기록)

1. **FRED/제재 데이터가 아예 저장이 안 되고 있었음** — `issue_data_collector.py`에서
   `fetch_fred_issue_indicators()`/`fetch_sanctions_data()` 결과가 메모리에서만 쓰이고
   파일로 저장된 적이 없었음. `fred_indicators_{date}.csv`, `sanctions_{date}.csv`로
   저장하도록 수정.

2. **작업 디렉터리에 따라 data 폴더 위치가 달라지는 버그** — `DATA_DIR = "data/issues"`처럼
   상대경로로 되어 있어서, 터미널을 프로젝트 루트에서 여느냐 `scripts/` 폴더에서 여느냐(또는
   VS Code Run 버튼)에 따라 서로 다른 곳에 데이터가 쌓였음. `issue_data_collector.py`,
   `gov_announcements_collector.py`, `build_database.py` 세 개 다 스크립트 파일 위치
   기준(`scripts/data/...`)으로 고정해서, 어디서 실행하든 항상 같은 폴더를 쓰게 수정.
   **실제 데이터는 항상 `scripts/data/` 밑에 있음** (프로젝트 루트의 `data/`는 예전 버전이 남긴
   레거시 폴더라 지금은 안 씀).

3. **`build_database.py`가 MySQL 접속 실패해도 종료 코드 0(성공)을 반환하던 버그** —
   `run_pipeline.py`처럼 subprocess로 호출하는 쪽에서 실패를 못 알아채는 문제였음.
   접속 실패 시 `sys.exit(1)`로 수정.

4. **한국 외교부(MOFA) RSS 피드 한글이 전부 깨져서 저장되던 버그** — 예전에 "MOFA 피드는
   EUC-KR"이라고 확인해서 하드코딩해뒀는데, 그 사이에 외교부가 인코딩을 UTF-8로 바꿈. 코드는
   여전히 EUC-KR로 강제 디코딩해서 한글이 전부 깨진 채(`寃곌낵` 같은 식) DB에 들어가고
   있었고, 그 결과 `match_issue()`의 한글 키워드 매칭도 안 되고 있었음. RSS 응답의 XML 선언
   (`<?xml ... encoding="...">`)을 파싱해서 인코딩을 자동 감지하도록 수정 — 하드코딩된 값에
   의존하지 않아서 나중에 또 바뀌어도 안전함. 실제 라이브 피드로 직접 검증 완료.
   **주의**: 이 버그가 있었을 때 수집된 예전 `gov_announcements` 행들(깨진 한글 제목)이
   DB에 남아있을 수 있음 — 필요하면 정리(삭제) 작업 별도로 하면 됨.

## 7. 아직 안 끝난 것 / 다음에 할 일

- `issue_gov_match` 카운트가 27로 늘어난 것 최종 확인 (MOFA 인코딩 수정 후 재수집·재적재 반영)
- OpenSanctions API 401 에러 — `.env`의 `OPENSANCTIONS_API_KEY`가 잘려서 등록됐을 가능성
  있음(표준 32자보다 짧음). 아직 미해결.
- 예전 깨진 한글로 들어간 `gov_announcements` 행 정리(선택 사항)
- **다음 큰 작업**: 이 MySQL 데이터를 가지고 대시보드 만들기 (Tableau 대체 스킬 어필용)
- `mysql` CLI를 PATH에 등록했으니, 앞으로는 전체 경로 안 쓰고 그냥 `mysql -u root -p`로
  접속 가능 (새 터미널에서)

