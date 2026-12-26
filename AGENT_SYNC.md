# Agent Sync Board

이 파일은 여러 AI 도구가 같은 저장소에서 병행 작업할 때 충돌을 줄이기 위한 **작업 이력 · 핸드오프 원장(append-only) 및 Git 동기화 프로토콜(§A/§B)**이다.

> **문서 역할 분리 (2026-12-26~)**:
> - **`STATUS.md` (저장소 루트)**: 모든 세션이 작업 시작 시 **가장 먼저 읽는 현재 상태 단일 진입점** (세션별 `현재 상태 · 최근 완료 · 다음 할 일` 스냅샷).
> - **`AGENT_SYNC.md` (이 파일)**: Active Work Board, 상세 핸드오프 로그, `§A`/`§B` 동기화 프로토콜 보관.
> - 새 AI 세션 진입 순서: `STATUS.md` → `PROJECT_CONTEXT.md` → 필요 시 `AGENT_SYNC.md` (긴 개발 이력은 `project-handoff.md`).

## Current Project Direction

- 현재 프로젝트는 국제정세 사건을 단정적으로 예측하는 시스템이 아니다.
- 현재 목표는 뉴스, 정부 발표, 독립 언론, Reddit 여론, 여론조사, 금융·무역 지표를 종합하는 공급망·지정학 리스크 조기경보 시스템이다.
- 새 작업에서는 “예측 성공/실패”보다 “위험 신호”, “근거”, “경보 단계”, “검증 가능성”을 우선한다.

## Tool Roles

### Codex

Codex는 주로 다음 작업을 맡는다.

- 저장소 구조 정리
- 문서 정합성 점검
- 코드·스크립트 수정
- GitHub에 올릴 변경 단위 정리
- 다른 AI 세션이 만든 결과의 충돌 검토

### ANTIGRAVITY

ANTIGRAVITY는 주로 다음 작업을 맡긴다.

- 특정 기능 구현
- 코드 자동 수정
- UI/대시보드 개선
- 수집기·파이프라인 실행 점검
- Codex가 정리한 요구사항을 코드로 반영

두 도구가 같은 파일을 동시에 고치지 않는 것이 원칙이다.

### Qwen Code (컨트롤타워 + 서브세션 파견, 2026-11-22~)

Qwen Code는 독립 챗세션을 여러 개 여는 분업 대신, 컨트롤타워 세션 하나가 트랙 작업을
서브세션으로 파견(`create_sub_session`)하고 결과를 수신해 diff 리뷰·검증·커밋·보드 반영까지
단일 수행한다. 프로토콜: `docs/current/CONTROL_TOWER_ORCHESTRATION.md`.

- 서브세션은 커밋·push·`AGENT_SYNC.md` 수정 금지 — 보드 발행 권한은 컨트롤타워에 단일화.
- 외부 도구(Cursor/ANTIGRAVITY) 세션이 병존하는 기간엔 기존 §A/§B 규약이 그대로 유효하다.

## Synchronization Protocol

Cursor / ANTIGRAVITY / 로컬 터미널이 **같은 폴더**(Desktop Junction → `C:\dev\international-analysis`)를 쓰더라도, **대화 컨텍스트·미커밋·fetch 시점**이 다르면 “최신”이 어긋나 보인다. 아래 두 모드를 구분한다.

### A. 상태 확인 동기화 (기본 — “동기화해줘 / 동기화된 내용 확인해봐”)

구현·Notion 전체 재발행을 **하지 않는다**. 항상 이 순서로 **짧게** 보고한다.

1. `git fetch origin` (및 `desktop-local` remote가 있으면 `git fetch desktop-local`)
2. tip 확인: `git log -1 --oneline` · `git status -sb` · origin/desktop-local tip이 HEAD와 같은지
3. `AGENT_SYNC.md` Active Work Board 상단 + 최신 handoff 날짜 줄만 요약
4. **미커밋/untracked**가 있으면 파일 목록만 명시 (커밋하지 말 것 — 사용자가 요청할 때만)
5. 보고 형식(고정):
   - **tip** (hash + subject)
   - **origin / desktop-local 일치 여부**
   - **지난 확인 이후 새 커밋** (있으면 3~8줄)
   - **보드 상단 변경** (있으면)
   - **워킹트리 dirty** (없으면 “깨끗”)

진실의 원천은 **git tip**이다. 에이전트 대화 요약보다 tip을 우선한다.

### B. Trio-Sync (명시 요청만 — “트리오 동기화 / Notion까지 / MD·GitHub·Notion 전부”)

사용자가 **Trio / Notion까지 / 3대 플랫폼**을 명시한 경우에만 아래를 순차 실행한다.

1. **마크다운(MD) 문서 최신화**:
   - `AGENT_SYNC.md`: 작업 보드 상태 갱신, 세션 Handoff·동기화 이력 기록.
   - 필요 시 `PROJECT_CONTEXT.md`, `docs/current/*` 정합.
2. **Notion** (`scripts/notion/notion_manager.py --all` 또는 동등):
   - 작업 보드 · MD 문서 보관소/이력 · 조기경보 리포트.
3. **GitHub**:
   - 관련 파일만 stage → commit → `git push origin <branch>` (비밀·`.env` 제외).

### 멀티 에이전트 운영 한 줄

| 역할 | 규칙 |
| --- | --- |
| ANTIGRAVITY | 구현 후 **commit + push** + `AGENT_SYNC` handoff 한 블록 |
| Cursor | 세션 시작·“동기화” 요청 시 **§A 상태 확인**부터. 구현은 Board의 in-progress 파일과 겹치지 않게 |
| 로컬 사용자 | 헷갈리면 `git fetch origin && git log -1 --oneline` — 그 tip이 최신 |

복사해 쓸 프롬프트: `docs/SESSION_PROMPTS.md` **§ Sync Status**.

---

## Active Work Board

작업을 시작하기 전에 아래 표에 한 줄을 추가하거나 기존 줄을 갱신한다.

| Status | Owner | Area | Files | Task | Last Updated |
| --- | --- | --- | --- | --- | --- |
| done | ANTIGRAVITY | preprocessing / nlp-libs-and-minhash-lsh | `scripts/automation/preprocess_signals.py`, `data/automation/*` 6종, `AGENT_SYNC.md` | 전처리 규칙 보강(`who` 공식출처 fallback·중화권 바이라인/행위자/타겟·공시/법안/통항급감 액션, Std `who` 미상 40.4%→19.3%, HP `MONITORING` 63.0%→40.2%) + optional NLP 라이브러리 4종(`ftfy`·`rapidfuzz`·`lingua`·`dateparser`) 연동(ISO-8601 파싱 100%) + `datasketch` MinHash LSH·해협 인덱스 연동(Std 비교 연산 97.9%·HP 89.6% 절감). 1,381건 → Std 619(T1 77/T2 78)·HP 95(T1 31/T2 64), `--self-test` 통과 | 2026-12-26 |
| done | ANTIGRAVITY | automation / always-on-ews-phase1 | `.github/workflows/daily_ews_batch.yml`, `scripts/automation/record_daily_ews_metrics.py`, `docs/handoff/ALWAYS_ON_EWS_AUTOMATION_HANDOFF_20261226.md`, `AGENT_SYNC.md` | 노트북 미가동(Always-On) 1단계 구축: GitHub Actions(07:30 KST) 전처리 브릿지+일별 분모 지표 append-only 기록기(`N=0`=`측정 대기`, 경보 피로도 50% 플래그)+선택 `DISCORD_WEBHOOK_URL` 알림 추가, `py_compile`·`--dry-run` 통과(현 스냅샷 `pending 4/7=57.1%`, `WARNING_HIGH_PENDING_RATIO`). 세션 1/2/2-1/4/5/6/8/10별 인수인계서 작성 완료 (커밋·푸시 승인 대기) | 2026-12-26 |
| done | Kimi Code (세션 2 수집·파이프라인) | collection / cn-hk-tw-rss-expansion | `scripts/collection/fetch_signal_gap_rss.py`, `config/source_registry/{local_media_feeds,government_sources}.yaml`, `data/signal_gap/*`, `docs/current/DATA_COLLECTION_GUIDE.md` | 중국·홍콩·대만 신규 공개 RSS 18종 등록·선택 수집(54건, 18/18 SUCCESS) 및 기존 70종+신규 18종 통합 재수집(873건, 88/88 SUCCESS) 완료. `--source-id`/`--with-source-id`/`--limit`/`--dry-run` 추가, 신규 소스는 기본 파이프라인 자동 추가 없음 | 2026-12-21 |
| done | ANTIGRAVITY | db / mysql-to-docker-pg-and-supabase-backup | `scripts/db/backup_postgres_to_supabase.py`, `AGENT_SYNC.md` | MySQL(13,461건)→Docker PostgreSQL 16+`pgvector 0.8.0`(39테이블·15,869건) 이관·신규 8종 적재 완료. Supabase(`hlyfkgfqwnrxzjkcjiyv`, PG 17+`pgvector 0.8.2`) 전용 격리 스키마 `intl_analysis` 구축(권한 회수·RLS·`security_invoker`·`search_path` 고정) 및 전체 39테이블(15,869건, 불일치 0건)·14뷰(14/14 `[OK]`) 백업·검증 완료 | 2026-12-21 |
| done | Kimi Code (전처리 세션 2-1) | preprocessing / romance-scam-guard-and-1217-refresh | `scripts/automation/preprocess_signals.py`, `data/automation/*` 6종, `AGENT_SYNC.md` | ① "Romance Scam Prevention Act" 연예노이즈 오분류 수정(입법 명칭+공식 소스 가드 최소 추가, `--self-test` 회귀 통과) ② 세션 2 재수집 트리거에 따라 양 모드 재생성: 입력 1141건 → Standard 498클(T1 59/T2 85)·High 102클(T1 29/T2 73), metrics 4.7%→8.4% / 11.5%→20.6% 개선(EDGAR XBRL) | 2026-12-19 |
| done | Kimi Code (검증·QA 세션 6) | validation / t9-t10-draft-and-precision-design | `docs/advisor_meeting/T9_T10_VALIDATION_PLAN_DRAFT_20261217.md`, `docs/advisor_meeting/PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md`, `data/false_alarm_missed_signal_log.csv`, `AGENT_SYNC.md` | §10.4.4 T9/T10 표 행 작성안 초안(코드 주석·의견서 §3 근거, VALIDATION_PLAN 본문 반영은 사용자 승인 대기)·Precision/Base Rate/Alert Rate 측정 설계안 1페이지(RS-20261027143228 기준, 분모 0='측정 대기' 규칙)·Stage 1 사전 점검(0/7, 시트 11-13 스냅샷 — 착수 전 `--export` 권고) 및 VAL-20261217-01~03 append-only 기록 | 2026-12-17 |
| review-needed | Kimi Code (세션 10 AI 에이전트 인프라) | agent-ops / s20-edge-status-and-mcp-pg-review | `AGENT_SYNC.md`, `docs/handoff/MCP_PG_MIGRATION_REVIEW.md` | ① S20 울트라: 마지막 폰 상태 `75199fe`(11-12)·12-05는 PC 수집 커밋, PC Tailscale `NoState`(로그인 해제)·8022/22 타임아웃으로 폰 생존 원격 확인 불가(재로그인 필요) ② PC Hermes/Discord 게이트웨이 중복 실행 0건(11-13 이후 종료, `gateway_state.json` PID 15112 stale) ③ MySQL↔PG 14개 뷰·컬럼 100% 일치 대조표 및 깨지는 경로 검토안 작성(실행 안 함) | 2026-12-17 |
| done | Kimi Code (세션 2 수집·파이프라인) | collection / govinfo-edgar-refresh-and-xbrl | `scripts/collection/fetch_govinfo.py`, `scripts/collection/fetch_sec_edgar.py`, `scripts/collection/fetch_congress_gov.py`, `scripts/collection/fetch_bluesky_public.py`, `config/source_registry/government_sources.yaml`, `data/{govinfo,sec_edgar,congress_gov,bluesky_public}/*` | GovInfo `--min-pub-date`(기본 2024-01-01, 소급 문서 배제)·EDGAR XBRL 수치(`financial_metrics`+요약) 보존·`PACKET=A` 정합·4개 수집기 `--limit`/`--dry-run` 추가 및 12-05 이후 재수집 완료(Congress 65·GovInfo 65·EDGAR 45·Bluesky 65) | 2026-12-17 |
| review-needed | Kimi Code (세션 4 DB·검증 저장소) | db / validation-load-and-mcp-review | `scripts/db/load_validation_audit.py`, `scripts/db/evidence_writer.py`, `tests/test_evidence_contract.py`, `docs/current/DATABASE_SETUP.md`, `AGENT_SYNC.md` | ① 검증 CSV 실적재(PG·MySQL 각 28건 INSERT·1건 중복 스킵, 재실행 dry-run 0/29 멱등 확인) ② TEST fixture cleanup dry-run 점검(run 1·경보 3·점수 9, `data_quality_audit` 기록 확인) — 삭제성 `--execute`는 명령어 제시 후 사용자 확인 대기 ③ MCP MySQL→PG 전환 검토안 `DATABASE_SETUP.md` §3.4 추가 | 2026-12-17 |
| done | Kimi Code (컨트롤타워 서브세션 3) | validation / t9-t10-escalation-triggers | `scripts/validation/run_multi_judge_audit.py`, `tests/recheck_triggers_20261217.py`, `data/validation/trigger_recheck_20261217.json` | T9(NIM 2차 overstated/insufficient→검수 지정, Gemma INVALIDATED 시 NIM 무시)·T10(규칙↔재판관 불일치→검수 지정) 트리거 추가, KPI 롤업 미변경, 오프라인 재계산으로 US_Policy_Tech nhr false→true·Middle_East T8+T9+T10·nhr 6→7 확인(`VAL-20261214-01` 해소) | 2026-12-17 |
| done | Kimi Code (컨트롤타워 서브세션 5) | dashboard / tone-audit-label-and-refresh | `scripts/dashboard/generate_dashboard_v2.py`, `output/dashboard/index.html`(gitignore 산출물) | "사람 검수 일치율 66.7%" 카드·타일을 "톤 분류 표본 검수 일치율 (4/6, 2026-09 tone_review_log, N=6)" 출처·분모 명시로 정정(`VAL-20261214-02` 해소), PG backend로 재생성(v_dashboard_current_alerts 1건), 멀티저지 부제 503/88 자동 갱신 | 2026-12-17 |
| done | Kimi Code (검증·QA 세션 6) | validation / stage1-gate-and-precision-review | `data/false_alarm_missed_signal_log.csv`, `AGENT_SYNC.md` | Stage 1 0/7·KPI 분모 0 확인, 대시보드 66.7%(구 9월 톤검수) 표기 혼동 위험·재판관/NIM 불일치 트리거 누락·로더 fixture/보류 매핑 점검 및 VAL-20261214-01~02 append-only 기록(검증 코드 미수정) | 2026-12-14 |
| done | Kimi Code (DB·검증 저장소) | db / dual-backend-check-and-cli-parity | `scripts/db/db_conn.py`, `scripts/db/evidence_writer.py`, `scripts/db/load_validation_audit.py`, `tests/test_evidence_writer_e2e.py`, `docs/current/DATABASE_SETUP.md` | Docker PG16 healthy 점검, 계약 30항목·양쪽 스크래치 e2e 각 22항목 ALL PASS, `evidence_writer`·`load_validation_audit`에 `--backend`·`backend=` 출력 정합 추가 및 `source_key IS NULL` 레거시 중복 방지, `db_conn` 평문 PG 비밀번호 기본값 제거(운영 DB 쓰기 0건) | 2026-12-14 |
| done | Kimi Code (전처리 세션 2-1) | preprocessing / granular-geo-and-supply-dict | `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/*` | 12-10 미커밋분(배터리·곡물 다국어 사전·5W1H target, GIS 세부 거점 `where_granular`, `event_thread_key`, `top_keywords`, Congress.gov·GovInfo FAST 브릿지) 실데이터 검증 완료(Standard 401 / High 79 클러스터) | 2026-12-14 |
| done | Qwen Code / 전처리 | preprocessing / main-rebase-and-latest-refresh | `data/automation/*` 6종, `AGENT_SYNC.md` | 브랜치를 origin/main(6b9ca54) 위로 rebase(12-07 작업 3커밋 선반영) 후 12-13 수집 기준 재실행: 입력 1100건 → Standard 473클러스터(T1 50/T2 72)·High-Purity 87(T1 26/T2 61). 커버리지 who 61.5%/81.6%·ISO 96.4%/92.0%·metrics 4.7%/11.5%. Bluesky 갱신분 통과율 95.3%/82.1%, GRAIN_FOOD 첫 태깅. 산식 세션 소비 가능 통보 | 2026-12-14 |
| done | ANTIGRAVITY | spatial / gis-dashboard-and-geocoding-refinement | `scripts/analysis/spatial_risk_overlay.py`, `scripts/run_pipeline.py`, `scripts/dashboard/prototype_data.py`, `scripts/dashboard/generate_dashboard_v2.py`, `scripts/dashboard/streamlit_dashboard.py`, `output/dashboard/index.html`, `AGENT_SYNC.md` | GIS 지오코딩 노이즈 보정(워싱턴 D.C./애리조나 팹·브뤼셀/벨트호벤 분리, `macro_region_centroid` 버퍼·최단거리 산출 제외), `run_pipeline.py`(`--prototype-refresh`, `--with-early-warning`) 자동 연동, 정적 HTML(Leaflet)·Streamlit(PyDeck) 인터랙티브 GIS 지도 최신화 및 보조 지표 가드레일 유지 | 2026-12-09 |
| done | Qwen Code / 전처리 | preprocessing / new-source-bridge-refresh | `scripts/pipeline/bridge_preprocess_lanes.py`, `scripts/automation/preprocess_signals.py`, `data/automation/*` 6종 | 12-05 신규 원천 3종(Congress.gov 65·GovInfo 83·SEC EDGAR 45) FAST 레인 브릿지 연동 + `OFFICIAL_SOURCE_HINTS`에 `congress.gov`·`govinfo.gov`·`sec.gov` 추가 → 입력 933→1226건, Standard 581클러스터(T1 66/T2 67)·High-Purity 87(T1 34/T2 53) 갱신. 커버리지: who 63.2%/83.9%, when-ISO 97.2%/93.1%, metrics 4.0%/13.8% | 2026-12-07 |
| done | ANTIGRAVITY | portfolio / narrative-sync | `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md`, `AGENT_SYNC.md` | 2026-12-03 기준 포트폴리오·발표 서사 최신화(피벗 서사, 로컬 4모델+550B Ultra+블라인드 HITL, PG16+pgvector 듀얼 백엔드 `evidence-contract-v1`, `EPSG:6933` 300km 버퍼 GIS 프로토타입 반영; `prof_kang_project/` 분리 유지 및 미완료 수치 과장 금지) | 2026-12-03 |
| done | Qwen Code / DB·검증 저장소 | db / evidence-layer-dual-backend | `scripts/db/evidence_writer.py`, `scripts/db/check_evidence_layer.py`, `scripts/db/manage_test_fixtures.py`, `tests/test_evidence_writer_e2e.py`, `docs/current/DATABASE_SETUP.md`, `docs/current/EVIDENCE_WRITER_CONTRACT.md` | 증거 계층 4종을 `db_conn.py` 경유 **PostgreSQL 우선·MySQL 폴백**으로 이관(방언 헬퍼 5종), `--backend` 플래그 신설, e2e를 양쪽 스크래치 DB에서 실행하도록 확장(각 21항목 ALL PASS), DATABASE_SETUP §3·§4를 PG 원천 기준으로 개편하고 방언 차이표 신설 | 2026-11-30 |
| done | ANTIGRAVITY | db / docker-postgres-pgvector-migration | `docker-compose.yml`, `scripts/db/postgres_schema.sql`, `scripts/db/postgres_new_tables.sql`, `scripts/db/migrate_mysql_to_postgres.py`, `scripts/db/load_new_datasets_to_postgres.py` | Docker 기반 PostgreSQL 16 + `pgvector 0.8.0` 컨테이너 구축, 기존 MySQL 31개 테이블(12,592건)·14개 뷰 전체 이관 검증(불일치 0건) 및 신규 8개 데이터셋(반도체·블루스카이·5W1H 정형신호·연방관보·의회·GovInfo·공간신호, +937건, 총 39개 테이블 13,529건) JSONB+GIN 적재 완료 | 2026-11-25 |
| done | Qwen Code / DB·검증 저장소 | db / evidence-contract-v1 | `docs/current/EVIDENCE_WRITER_CONTRACT.md`, `docs/current/DATABASE_SETUP.md`, `scripts/db/evidence_writer.py`, `scripts/db/load_validation_audit.py`, `scripts/db/check_evidence_layer.py`, `scripts/db/create_views.sql`, `scripts/db/build_database.py`, `tests/test_evidence_contract.py`, `tests/test_evidence_writer_e2e.py` | 증거 계층 입력 계약 확정: writer가 §5 근거 요건·§10.4.7 검수 완료 게이트를 DB 전에 강제, `local_key`/`source_key`로 오연결·재적재 차단, `v_alert_validation_summary` KPI 범위 분리, 읽기 전용 점검 CLI 신설 | 2026-11-23 |
| done | ANTIGRAVITY | spatial / geopandas-risk-overlay | `config/spatial/supply_chain_assets.geojson`, `scripts/analysis/spatial_risk_overlay.py`, `AGENT_SYNC.md` | `geopandas 1.2.0` 설치 및 지적학·GIS 공간 리스크 중첩 프로토타입 구축 (5대 해협 Polygon + 6대 반도체·희토류 거점 Point, `EPSG:4326`→`EPSG:6933` 미터 투영 300km 버퍼·`gpd.sjoin` 교차·최단거리 산출, 실행 테스트 대기) | 2026-11-23 |
| done | Qwen Code / 검증·QA | validation / tev1-review-and-cross-audit | `data/validation_backtest_log.csv`, `data/false_alarm_missed_signal_log.csv`, `AGENT_SYNC.md` | tev1 불일치 5건 검수 판정 append(revise 2·accept 3, 단일 검수자 잠정)·오탐/evidence_gap 7건 기록·ANTIGRAVITY 검증단 보강 역검수 전 항목 실측 통과·게이트 보고(Stage 1 잠금 0/7, KPI 분모 0) | 2026-11-23 |
| done | ANTIGRAVITY | validation / critic-ablation-and-rule-kpi | `scripts/validation/run_multi_judge_audit.py`, `scripts/validation/generate_expert_review_report.py`, `data/validation/multi_judge_audit_latest.json`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT.md`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT_A4.docx`, `AGENT_SYNC.md` | [마무리 완료] 사용자 결정에 따라 `deepseek-r1:7b` 재설치 생략, 현행 4모델(`nemotron-3-nano:4b` Critic 포함) + `--nim-escalate` 전수 감사 재실행(7/7 오류 0건, `rule_vs_judge_kpi` 일치 5/7·불일치 2/7, `gemma2` 저비용 필터로 NIM 3건 절감·3건 `ok`) 및 `EXPERT_VALIDATION_REPORT` MD/DOCX 재생성 완료 | 2026-12-10 |
| done | Qwen Code / Control Tower | prototype+validation+docs / first-dispatch-batch | `scripts/dashboard/prototype_data.py`, `scripts/dashboard/generate_dashboard_v2.py`, `scripts/dashboard/streamlit_dashboard.py`, `docs/advisor_meeting/STAGE1_BLIND_REVIEW_PROCEDURE.md`, `docs/SESSION_PROMPTS.md` | 서브세션 첫 병렬 파견(D1·D2·D3) 수신·diff 리뷰·py_compile 검증·커밋: 대시보드에 11-20 전처리 세밀화 반영(5W1H 커버리지 타일·High-Purity 근거 표·결측 '확인 필요' 가드레일, 산식 미연결), Stage 1 블라인드 검수 1장 절차서 신설, SESSION_PROMPTS 우선순위를 11-22 라이브 기준 갱신 | 2026-11-23 |
| done | Qwen Code / Control Tower | orchestration / control-tower-subsession-model | `docs/current/CONTROL_TOWER_ORCHESTRATION.md`, `docs/SESSION_PROMPTS.md`, `AGENT_SYNC.md`, `PROJECT_CONTEXT.md` | 다중 세션 분업+MD 보드 조율을 대체: 컨트롤타워 1세션이 서브세션으로 트랙 작업 파견, 보드 발행·커밋 권한 단일화 프로토콜 도입 | 2026-11-22 |
| done | ANTIGRAVITY | preprocessing / fine-grained-nlp-refinement | `scripts/automation/preprocess_signals.py`, `data/automation/canonical_signals*.json` | 전처리 세밀화 고도화: 바이라인·제어문자 제거(`clean_text_fine`), 페르시아어(`fa`) 분리·다국어 5W1H 추출(High-Purity `who` 미상률 22.7%→6.3%), 토픽 드리프트·중복 클러스터 병합, 시점 ISO-8601 통일 및 정량 수치(`extracted_metrics`) 추출 완료 | 2026-11-20 |
| done | ANTIGRAVITY | validation / mistral-presiding-judge-and-expert-report | `scripts/validation/run_multi_judge_audit.py`, `scripts/validation/human_blind_review.py`, `scripts/validation/generate_expert_review_report.py`, `data/validation/multi_judge_audit_latest.json`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT.md`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT_A4.docx` | `mistral:7b` 재판관(Presiding Judge) 도입·7개 권역 전수 감사(오류 0건), Stage 2 블라인드 검수 CLI 연동 및 연구실(교수님·대학원생)·Bluesky 이중 검증 보고서(MD/DOCX) 생성 완료 | 2026-11-18 |
| done | ANTIGRAVITY | prototype / integrated-e2e-and-notion-redesign | `scripts/dashboard/prototype_data.py`, `scripts/dashboard/generate_dashboard_v2.py`, `scripts/dashboard/streamlit_dashboard.py`, `scripts/run_pipeline.py`, `output/dashboard/index.html`, `docs/current/*` | 통합 프로토타입 구축: E2E 오케스트레이터(`--with-early-warning`, `--prototype-refresh`, `--nim-escalate`), 정적 HTML + Streamlit 통합 관제 뷰 연결, Notion 허브 3열 카드·Mermaid 그래프·요약표 개편 및 핵심 MD 문서 최신화 | 2026-11-16 |
| done | ANTIGRAVITY | validation / nemotron-hybrid-judge | `scripts/validation/run_multi_judge_audit.py`, `scripts/validation/human_blind_review.py`, `data/validation/multi_judge_audit_latest.json`, `AGENT_SYNC.md` | `deepseek-r1:7b` 삭제 및 `nemotron-3-nano:4b`(2.8GB 로컬) 교체, `--nim-escalate`(`nvidia/nemotron-3-ultra-550b-a55b`) 2차 심층 감사 연동 및 7개 권역 하이브리드 감사 실행(6/7 NIM `ok`, `Global_Trade_Investigative` 1건 `call_error`) | 2026-11-16 |
| done | ANTIGRAVITY | agent-ops / s20-ultra-migration | `S20 Ultra (Termux Ubuntu 26.04)`, `AGENT_SYNC.md` | Hermes Agent 24/7 모바일 관제탑 S20 울트라(proot-distro Ubuntu 26.04) 이관 및 Termux 수집기 폴더 심볼릭 링크 연동 완료 (`gemini-3.1-flash-lite` 1,500 RPD, PC 게이트웨이 정지) | 2026-11-16 |
| done | ANTIGRAVITY | validation / human-blind-review-cli | `scripts/validation/human_blind_review.py`, `data/validation/pending_blind_review_stage1.csv`, `scripts/validation/run_multi_judge_audit.py` | §10.4.3 블라인드 2단계 사람 검수 CLI(`--export`, `--interactive`, `--reveal`, `--status`) 구축, 7개 권역 Stage 1 시트 추출 및 Notion 검증 단계 페이지 신설 | 2026-11-16 |
| done | ANTIGRAVITY | validation / multi-judge-audit-runner | `scripts/validation/run_multi_judge_audit.py`, `data/validation/multi_judge_audit_latest.json`, `data/tev1_backtest_results.json` | §10.4 다자간 직교 검증단(`tev1`·`Gemma2`·`DeepSeek-R1`) 실행기 구현 및 7개 권역 실측 감사·`tev1` 10건 백테스트 완결 | 2026-11-14 |
| done | ANTIGRAVITY | llm-analysis / 3-tier-signal-gap-refresh | `scripts/analysis/analyze_signal_gap.py`, `data/signal_gap/signal_gap_analysis.json` | LLM 3-Tier(Qwen 2.5 팩트추출 ➔ EXAONE 3.5 한국어 브리핑 & Llama 3.1 영문 정제) 및 결정론적 경보 산식 재분석 완결 (독립 검증단은 QA 세션 분리 보존) | 2026-11-13 |
| done | ANTIGRAVITY | preprocessing / nlp-event-tuple-and-language-labeling | scripts/automation/preprocess_signals.py, scripts/pipeline/bridge_preprocess_lanes.py, data/automation/* | 텍스트마이닝·자연어처리 연계: 5W1H 정형 이벤트 튜플(who/action/target/where/when/threat_severity) 자동 추출기 및 ISO-639 다국어 라벨링(10개 언어 감지·교차언어 클러스터 지표) 구현 완료 | 2026-11-13 |
| done | ANTIGRAVITY | agent-ops / hermes-optimization | `config.yaml`, `SOUL.md`, `nul` 삭제 | Hermes Agent 추론 엔진 전면 교체(Groq Qwen 27B ➔ Google Gemini 3 Flash Preview 100만 토큰), SOUL.md 프로젝트 맵 주입, Windows nul 장치 충돌 제거 및 백그라운드 게이트웨이(PID: 8780) 정상 재기동 완료 | 2026-11-12 |
| done | ANTIGRAVITY | agent-ops / hermes-discord-mcp | `AGENTS.md`, `config.yaml`, `SOUL.md`, `docs/current/AI_AGENT_SESSION_PROMPT.md`, `docs/SESSION_PROMPTS.md` | Hermes Agent 인프라 구축, Discord 모바일 원격 연동, MySQL MCP 연동, 토큰 최적화 및 AI 에이전트 전담 세션(세션 10) 분리 인수인계 완료 | 2026-11-12 |
| done | ANTIGRAVITY | collection / semiconductor-value-chain | scripts/collection/fetch_semiconductor_market.py, data/semiconductor_market/*, pp.py | 반도체 3대 밸류체인(필라델피아SOX·NVDA·TSMC·하이닉스 / 4대 독점장비 ASML·AMAT·LRCX·KLAC / 신에츠 웨이퍼·희토류 / TrendForce DRAM·GDDR 현물가) 통합 수집기 구축 및 관제센터 연동 완료 | 2026-11-10 |
| done | Cursor Agent / preprocess | preprocessing / standard-refresh | `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/canonical_signals_latest.json`, `data/automation/preprocess_*_latest.json`, `AGENT_SYNC.md` | standard 전처리 재실행 완료: 795→373 클러스터·223 배제. high는 기존 최신 유지 | 2026-11-10 |
| done | ANTIGRAVITY | workspace / cleanup-and-korean-labeling | `00_프로젝트_핵심문서`, 01~06 정션, `.gitignore` | 불필요 Docker/Airflow/임시파일 18종 삭제 및 직관적인 7대 한글 번호표 폴더 구축 완료 (핵심 MD 파일 4종 한글화 보관함 연동) | 2026-11-10 |
| done | ANTIGRAVITY | collection / us-tech-politics-expansion | `scripts/collection/fetch_bluesky_public.py`, `scripts/collection/fetch_signal_gap_rss.py`, `scripts/automation/preprocess_signals.py` | 미국 뉴스·기술안보 수집망 보강: 젠슨 황/엔비디아 스파이 의혹 첩보전 및 미 중간선거/의회/CHIPS Act 쿼리·RSS 신설 (57개 정형 클러스터 및 13개 소스 TIER_1 군집 형성 검증) | 2026-11-10 |
| done | Cursor / Control Tower | sync / multi-agent-status-protocol | `AGENT_SYNC.md`, `docs/SESSION_PROMPTS.md`, `.cursor/rules/agent-sync-status.mdc` | 「동기화해줘」= §A tip/보드/dirty 짧은 보고 고정. Trio는 명시 시에만. 타 세션용 Sync Status 프롬프트 등록 | 2026-11-09 |
| done | ANTIGRAVITY | collection / zero-byte-multimodal-collectors | `scripts/collection/fetch_telegram_public.py`, `scripts/collection/fetch_bluesky_public.py`, `scripts/collection/fetch_signal_gap_rss.py`, `scripts/collection/gov_announcements_collector.py`, `config/source_registry/*` | 0-Byte 무다운로드 멀티모달 수집기 4종 고도화(Telegram Photo/Video/지도단문 보존, Bluesky embed.images/alt_texts/video, RSS/Gov media:content·enclosure·PDF 보존) 및 34개 글로벌 싱크탱크·독립언론 확장(Standard 멀티모달 클러스터 35→120건, High 9→23건) | 2026-11-06 |
| done | ANTIGRAVITY | preprocessing / multimodal-stage1 | `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `docs/current/PREPROCESSING_SESSION_PROMPT.md` | 1단계 무다운로드 멀티모달(이미지·영상·문서 URL & Alt-Text 추출, 시각노이즈/밈 필터링, 4대 시각 모달리티 태깅) 구축 및 최신 725건(Standard 339 / High 35 클러스터) 정제·수집 세션 가이드라인 수립 완료 | 2026-11-06 |
| done | Cursor / Validation·QA | validation / multi-judge-criteria | `docs/current/VALIDATION_PLAN.md` (§10.4), `docs/evidence/early_warning_backtest_report.md`, `AGENT_SYNC.md` | 검증단(tev1/Gemma/DeepSeek) 직교 판정·블라인드 Stage1/2·트리거·KPI 문서화. 외부 자문 합의 반영. Trio-Sync | 2026-11-05 |
| done | ANTIGRAVITY | collection / bluesky-telegram-integration | `scripts/collection/fetch_bluesky_public.py`, `scripts/collection/fetch_telegram_public.py`, `scripts/collection/run_phone_collector.py`, `dags/early_warning_pipeline_dag.py` | 블루스카이(AT Protocol 8대 쿼리) 공식 수집기 신설, 텔레그램 OSINT 경량화 및 S20 울트라 8대 수집기 체제 확장 완료 | 2026-11-05 |
| done | ANTIGRAVITY | preprocessing / high-purity-engine | `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/*high_purity*` | 고순도 모드(`--purity-mode high`) + 신규 Bluesky·Telegram 8대 수집 체제(451건) 브릿지 연동 완료 (Standard 242건 / High-Purity 29개 핵심 클러스터 압축) | 2026-11-05 |
| done | ANTIGRAVITY | preprocessing / signal-filtering | `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/*` | 4단계 다국어 전처리 고도화(7개국어+CJK 노이즈·외교의전 배제, 정규화, 중복군집화, 5대해협·한국6대공급망 태깅) 및 4대 레인 브릿지 구현 완료 | 2026-11-03 |
| done | Cursor Agent / collection | sync / trio-platform + edge-verify | `AGENT_SYNC.md`, Notion hub/board/docs/report, GitHub `cursor/actions-light-collection` | 폰 `--sync-git` 원격 검증(0a45c12·6/6·gov path) 후 Trio-Sync(MD→Notion→GitHub) | 2026-11-03 |
| done | Cursor Agent / collection | edge / phone-git-sync-harden | `scripts/collection/run_phone_collector.py`, `start_phone.sh` | Termux git 작성자·rebase abort·push 힌트 보강. 사용자 수정·푸시 후 `data(edge)` 3커밋·gov_announcements 원격 반영 확인 | 2026-11-03 |
| done | ANTIGRAVITY | orchestration / edge-to-core-pipeline | `scripts/collection/run_phone_collector.py`, `dags/early_warning_pipeline_dag.py`, `data/phone_collector_status.json` | 엣지-코어 2-Tier 분산 파이프라인 완결: S20 울트라 6대 수집기(6/6 성공) 실기기 Git 자동 푸시 및 PC 동기화 검증 완료 | 2026-11-03 |
| done | ANTIGRAVITY | data-collection / packet-a-federal-register | `scripts/collection/fetch_federal_register.py`, `config/source_registry/government_sources.yaml`, `scripts/run_pipeline.py` | 패킷 A Federal Register 공식 REST API 선택 수집기 구현 및 source_registry 연동 완료 | 2026-11-03 |
| done | ANTIGRAVITY | preprocessing / session-prompt | `docs/current/PREPROCESSING_SESSION_PROMPT.md`, `docs/SESSION_PROMPTS.md` | 비정형 데이터 전처리 및 신호 필터링 전담 세션 분리 프롬프트 작성 및 등록 완료 | 2026-11-02 |
| done | ANTIGRAVITY | collection / 24-7-edge-runner | `scripts/collection/run_phone_collector.py`, `start_phone.sh`, `scripts/collection/fetch_signal_gap_rss.py` | 갤럭시 S20 울트라(Termux) 24/7 무중단 자동 수집 러너 구축, pandas 의존성 제거 및 5/5 수집 검증 완료 | 2026-11-03 |
| done | Cursor / Control Tower | control-tower / scope | `docs/current/PROJECT_PLAN.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md` | 미국 국내·동맹·경쟁/대립축 6대 감시축 확정(예측 금지). 패킷 A+B 동시 착수 지시 | 2026-10-30 |
| done | Cursor / Control Tower | runtime / python-3.13 | `.venv`, `.python-version`, `requirements.txt`, `README.md`, `PROJECT_CONTEXT.md`, `docs/SESSION_PROMPTS.md` | 표준 런타임 Python 3.13(.venv) 전환 및 세션 프롬프트 정리 — PR #5 | 2026-10-30 |
| done | Cursor / Control Tower | sync / trio-platform | `AGENT_SYNC.md`, Notion hub/history/board, GitHub PR #5 | 트리오 동기화(MD→Notion→GitHub/PR) 완료 | 2026-10-30 |
| done | Cursor / Control Tower | automation / cloud-light-collection | `.github/workflows/daily_pipeline.yml`, `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md` | GitHub Actions 일일 수집 경로 복구 → light RSS lane (gov/WH/signal-gap/financial). LLM·DB·GDELT 제외 | 2026-10-31 |
| done | Cursor / Control Tower | dashboard / local-html-console | `scripts/console/app.py`, `scripts/console/static/index.html`, `README.md`, `docs/current/DATA_COLLECTION_GUIDE.md` | 로컬 통합 HTML 콘솔 프로토타입(원클릭 run_pipeline/light). 배포·Airflow·LLM 미포함 | 2026-11-02 |
| done | Cursor Agent / collection | data-collection / gov-path-fix | `scripts/collection/gov_announcements_collector.py`, `scripts/db/build_database.py`, `scripts/collection/run_phone_collector.py` | 정부 발표 산출 경로 `data/gov_announcements/` 통일(폰 --sync-git 누락 수정) + rebase 실패 시 push 중단 | 2026-11-03 |
| done | Cursor Agent / collection | data-collection / US-domestic + allies | `config/source_registry/government_sources.yaml`, `config/source_registry/SCHEMA.md`, `scripts/collection/*` | 패킷 A+B registry + Federal Register는 ANTIGRAVITY가 선택 수집기까지 연결. 경로 수정만 후속 | 2026-11-03 |
| done | Cursor Agent / collection | data-collection / X public API | `scripts/collection/fetch_x_public.py`, `scripts/run_pipeline.py`, `config/source_registry/opinion_sources.yaml`, `docs/current/DATA_COLLECTION_GUIDE.md` | 공식 X recent search 선택 수집기(`--with-x`). 기본 파이프라인 미호출·종량제 고지 | 2026-11-02 |
| done | Cursor Agent / preprocess | automation / noise-relevance-filter | `scripts/automation/preprocess_signals.py`, `AGENT_SYNC.md` | 연예·스포츠·광고·비지정학 기사 hard-drop + 관련도 관문 강화 (LLM 전 필수 필터) | 2026-11-02 |
| done | ANTIGRAVITY | data-collection / competitor-axis roles | `config/source_registry/*`, signal_gap 소스 | 패킷 C: relationship_role 태깅·OFAC/BIS registry (A/B 스키마 정렬 후) | 2026-11-02 |
| done | ANTIGRAVITY | db / pipeline / cross-verification | `scripts/run_pipeline.py`, `scripts/db/load_cross_verification_to_db.py`, `scripts/db/create_views.sql` | 해협 센서·공급망 사건 교차검증의 DB 적재와 대시보드 뷰 연동 | 2026-10-02 |
| done | ANTIGRAVITY | data-collection / supply-chain-sensors | `scripts/collection/fetch_maritime_chokepoints.py`, `scripts/analysis/cross_verify_events.py`, `data/maritime_chokepoints/`, `data/event_cross_verification/` | 해협·시장 센서 수집 및 복수 계통 교차검증 | 2026-10-02 |
| done | ANTIGRAVITY | data-collection / public-opinion | `scripts/collection/fetch_local_opinions.py`, `scripts/collection/fetch_google_trends.py`, `data/local_opinions/`, `data/google_trends/` | 대안 로컬 여론·검색 트렌드 센서 구축 | 2026-09-29 |
| review-needed | ANTIGRAVITY | dashboard / ui | `scripts/dashboard/streamlit_dashboard.py` | Streamlit 대시보드 유지보수 및 고도화 — 컨트롤타워 정정: 마지막 커밋 `2cfcaf5`(11-27)로 코드는 반영된 상태, 현재 미커밋 변경 없음. 클로즈 여부는 소유 세션 확인 필요 | 2026-12-02 |
| done | Cursor / dashboard-report | dashboard / html-ui | `scripts/dashboard/generate_dashboard_v2.py`, `output/dashboard/` | Information 축 과장 표현 교정(국민 여론·하드코딩 Critical·WATCH 후보 제거) 후 HTML 재생성 | 2026-10-28 |
| done | ANTIGRAVITY | llm-pipeline / 3-tier-canonical-pivot | `scripts/analysis/analyze_signal_gap.py`, `scripts/analysis/analyze_middle_east_osint.py`, `scripts/analysis/analyze_ib_insights.py`, `scripts/validation/verify_model_consensus.py`, `data/signal_gap/signal_gap_analysis.json` | 16GB 갤북5 프로 최적화 3단계 순차 파이프라인(Qwen2.5:7b 다국어 추출 → EXAONE 3.5 한국어 브리핑 & Llama3.1:8b 영어 브리핑) 구축 및 실증 완료 | 2026-11-02 |
| done | ANTIGRAVITY | llm-analysis / alert-scoring | `scripts/validation/backtest_tev1.py`, `scripts/analysis/analyze_signal_gap.py`, `data/tev1_backtest_results.json`, `scripts/dashboard/generate_dashboard_v2.py` | tev1 10건 동결 사례 시운전 10/10 호출 완결(일치 5/불일치 5 감사 트리거), 대시보드 결측치 가드레일 보강 | 2026-11-02 |
| done | Codex | docs / session-sync | `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `project-handoff.md` | 현재 방향, 센서 분류, 교차검증 규칙, 세션 상태 문서 정리 | 2026-10-02 |
| done | Codex | dashboard / Figma handoff | `docs/current/DASHBOARD_SESSION_PROMPT.md`, `PROJECT_CONTEXT.md`, `AGENT_SYNC.md` | Figma의 5대 감시축 균형 UI와 비상 관제 화면을 대시보드 세션에 인수인계 | 2026-10-04 |
| done | ANTIGRAVITY | dashboard / report / docs-sync | docs/, scripts/dashboard/generate_dashboard_v2.py | 최신 MD(수집 레인 아키텍처, 스크립트 인벤토리, 지도교수 면담자료) 확인 및 대시보드 뷰/표현 정합성 검증 | 2026-10-11 |
| done | Codex | data-collection / GDELT quota safety | `scripts/collection/gdelt_cloud_budget.py`, `scripts/collection/fetch_gdelt_cloud_events.py`, `scripts/run_pipeline.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md` | Academic & Research 월 5,000 QU에 맞춘 기본 비활성·로컬 월/일 안전상한·요청 간격·사용량 영수증 적용 | 2026-10-13 |
| done | Codex | data-collection / White House official | `scripts/collection/fetch_whitehouse_official.py`, `scripts/run_pipeline.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md` | 백악관 공식 RSS 우선 수집기 초안과 제한적 사이트맵 보완을 선택 플래그로 연결 | 2026-10-15 |
| done | Codex | handoff / White House collector | `docs/current/ANTIGRAVITY_WHITEHOUSE_HANDOFF_PROMPT.md`, `docs/current/DATA_COLLECTION_SESSION_PROMPT.md` | 백악관 수집기 범위·검증 경계·드라이런 절차를 ANTIGRAVITY 인수인계 프롬프트로 정리 | 2026-10-15 |
| done | Cursor / DB-evidence | db / validation-store | `scripts/db/evidence_writer.py`, `scripts/db/load_validation_audit.py`, `scripts/db/manage_test_fixtures.py`, `scripts/db/create_views.sql`, `docs/current/DATABASE_SETUP.md` | 증거 계층 트랜잭션 writer·검증 감사 적재·TEST fixture 관리 | 2026-10-28 |
| done | Cursor Agent | data-collection / Media Cloud Search API | `scripts/collection/fetch_mediacloud.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md` | 구호스트 DNS 실패 확인 후 공식 `search.mediacloud.org` + Token 인증으로 후보 수집기 갱신(기본 파이프라인 미연결) | 2026-10-28 |
| done | Cursor Agent | data-collection / source-registry | `config/source_registry/*`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md` | source_registry 초안(source_role/required/fallback/license_access_note) + 백악관·정부 RSS 공통 스키마·dedupe 규칙 | 2026-10-28 |
| done | ANTIGRAVITY | integration / notion & docs-sync | `scripts/notion/*`, `project-handoff.md`, `docs/current/NOTION_INTEGRATION_GUIDE.md`, `docs/REPOSITORY_STRUCTURE.md`, `scripts/README.md` | 로컬 MD 전체 작업 이력 반영 및 Notion 4대 연동(작업 보드·문서 보관소·작업 이력·리포트) 동기화 완결 | 2026-10-28 |
| done | ANTIGRAVITY | docs / notion-sync | AGENT_SYNC.md, project-handoff.md, scripts/notion/* | 전체 작업 내역 MD 문서 최신화 및 노션 허브·종합 현황 실시간 동기화 | 2026-10-28 |
| done | ANTIGRAVITY | automation / anomaly-scanner | scripts/automation/*, docs/current/DATA_COLLECTION_ROADMAP.md, docs/current/PYTHON_SCRIPT_INVENTORY.md | 글로벌 이상 징후 무인 스캐너 & 지능형 전처리 파이프라인 구축 및 노션 퍼블리싱 연동 완결 | 2026-10-29 |
| done | Cursor Agent | automation / anomaly-scanner-review | `scripts/automation/auto_anomaly_scanner.py`, `scripts/automation/preprocess_signals.py`, `scripts/notion/publish_notion_report.py`, `docs/current/DATA_COLLECTION_ROADMAP.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md` | ANTIGRAVITY 초안 검증·문서 깨짐 수정·Alert Level 오인 표현 제거·`--dry-run` 확인 | 2026-10-29 |
| done | ANTIGRAVITY | sync / trio-platform-sync | `AGENT_SYNC.md`, `assets/`, GitHub, Notion | 전체 파이프라인 아키텍처 다이어그램 및 3대 플랫폼(MD·GitHub·Notion) 일괄 동기화 | 2026-11-02 |
| done | ANTIGRAVITY | orchestration / airflow-docker-setup | `docker-compose.yaml`, `dags/early_warning_pipeline_dag.py`, `docs/current/AIRFLOW_SETUP_GUIDE.md`, `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md` | Docker 기반 Apache Airflow 2.10.2 표준 컨테이너 환경 구축, 4-Lane 병렬 수집 DAG 시운전 검증 및 포트폴리오 엔지니어링 서사 반영 | 2026-11-02 |
| done | ANTIGRAVITY | validation / tev1-role-clarification | `scripts/validation/backtest_tev1.py`, `scripts/automation/preprocess_signals.py`, `docs/current/VALIDATION_PLAN.md` | 번역·분석 모델(Qwen/EXAONE/Llama)과 독립 검증 모델(tev1)의 엄격한 역할 분리 및 다국어 5단계 전처리 필수화 확립 | 2026-11-02 |
| done | ANTIGRAVITY | validation / multi-model-suite-setup | `Ollama`, `docs/current/VALIDATION_PLAN.md`, `docs/current/LLM_SYSTEM_SUMMARY.md` | tev1 보완 다자간 검증단 구축: DeepSeek-R1:7b(추론·비판) 및 Gemma2:9b(사실성 감사) 다운로드 및 6대 모델 역할 체계 완결 | 2026-11-05 |
| done | ANTIGRAVITY | data-collection / latin-america-expansion | `scripts/collection/*`, `scripts/automation/*`, `config/source_registry/*`, `docs/current/*` | 중남미 대륙 감시 강화: 브라질 대선·룰라정부·원자재(원유/대두/리튬) 및 파나마 운하 병목 센서 구축 | 2026-10-29 |
| done | ANTIGRAVITY | integration / notion-radar-live | `scripts/notion/push_radar_signal.py`, `.env` | 신규 생성된 실시간 글로벌 이상 징후 레이더 DB 스키마 주입 및 실시간 신호 전송 연동 완료 | 2026-10-29 |

Status 값은 `open`, `in-progress`, `review-needed`, `done`, `blocked` 중 하나를 쓴다.

2026-12-26 [ANTIGRAVITY / preprocessing · 규칙 보강 + optional NLP 라이브러리 + MinHash LSH 연동 Handoff]
- 한 일:
  1. 실측 감사 기반 규칙 보강(`OFFICIAL_SOURCE_ACTOR_FALLBACKS`, 중화권 간체/번체 바이라인·행위자·타겟, `iranian`/`القوات المسلحة`/동맹국 행위자, 신규 액션 `CORPORATE_FILING_DISCLOSURE`·`LEGISLATION_OR_BILL_ACTION`·`MARITIME_TRAFFIC_DROP`). 동일 1,385건 기준 Standard `who` 미상률 40.4%→19.3%, High-Purity `MONITORING_OR_GENERAL_EVENT` 63.0%→40.2% 개선.
  2. `.venv`(Python 3.13)에 `ftfy 6.3.1`, `rapidfuzz 4.0.1`, `lingua-language-detector 2.2.0`, `datasketch 2.1.0`, `dateparser 1.5.1`, `pytest 9.2.0` 설치 후 optional import(미설치 환경 fallback)로 연동. ISO-8601 `when` 파싱률 100%(607/607, 87/87), 라틴 언어 감지 정밀화 확인.
  3. `datasketch` 기반 `MinHash(num_perm=64)` + `MinHashLSH(threshold=0.15)` 및 해협 인덱스(`cp_index`) 후보 축소 구현. 실측(1,381건): Standard 5,979 / 279,661 쌍(**97.9% 절감**), High-Purity 1,653 / 15,933 쌍(**89.6% 절감**).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `data/automation/canonical_signals_latest.json`, `data/automation/canonical_signals_high_purity_latest.json`, `data/automation/preprocess_rejects_*.json`, `data/automation/preprocess_summary_*.json`, `AGENT_SYNC.md`.
- 확인한 것: `py_compile`, `--self-test`(4건→3클러스터) 통과. 1,381건 기준 Standard 619(T1 77/T2 78)·High-Purity 95(T1 31/T2 64), 6대 공급망 전원 포착 유지.
- 참고: 전체 소요 시간(6m40s) 병목은 클러스터링 루프가 아니라 기사별 `lingua`/`dateparser` 호출이므로, 필요 시 캐싱·경량화 가능. 타 세션 파일(`pending_blind_review_stage1.csv`, `공부용/`, `prof_kang_project/reports/`, `조기경보기/`, `준기에게.md`)은 비접촉.

2026-12-21 [Kimi Code / 세션 2 수집·파이프라인 · 중국·홍콩·대만 RSS 18종 확장 Handoff (커밋·push 완료: `176ff72` 소스/기능, `cb4beac` 데이터 갱신)]
- 한 일: ① 신화사 EN/中 5종 → ② RTHK Greater China + 홍콩 정부 공보 중/EN → ③ HKFP + 端傳媒 → ④ SCMP 중국/홍콩/경제 → ⑤ 자유時報 정치/국제 + ETtoday + 뉴톡 + 공視 순으로 18개 공개 RSS를 registry에 등록하고 개별 드라이런·실수집·영수증 검증. 신화사는 관영 서사, 홍콩 정부 공보는 `official_statement`로 분리. ②~⑤의 언론 11종과 신화사 5종(총 16종)은 `local_media_feeds.yaml`, 공보 2종은 `government_sources.yaml`에 등록.
- 바꾼 파일: `config/source_registry/local_media_feeds.yaml`, `government_sources.yaml`, `scripts/collection/fetch_signal_gap_rss.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `data/signal_gap/receipt_latest.json`, `rss_signal_gap_latest.csv`, 단계별 `receipt_cn_hk_tw_p1~p5_latest.json`·`rss_signal_gap_cn_hk_tw_p1~p5_latest.csv`, 본 보드.
- 수집기 연결: registry 로더와 `--source-id`(선택만), `--with-source-id`(기본 목록에 명시 추가), `--limit`, `--dry-run`, `--output-tag` 추가. 신규 18종은 모두 `pipeline_default: false`이며 무인자 기본 실행은 기존 70종만 계획하는 것을 드라이런으로 확인. 레코드에 `Raw_Ref`·`Canonical_URL` 추가, 기존 `Content_Hash`·라이선스·접근 상태 보존.
- 확인한 것: Python 3.13 `py_compile` 통과. 단계별 `--limit 3` 실수집 54건, 18/18 소스 `SUCCESS`, 필수 추적 필드 54/54·해시 중복 0. 명시적 통합 실행은 기존 70종+신규 18종 = 88/88 `SUCCESS`, 총 873건(신규 180건)이며 행 수↔영수증 873/873 일치, `alert_level_set=false`·`verification_state_set=false` 유지. 전체 registry 신규 18종 ID 중복·fallback 대상 누락 0건. `git diff --check`(데이터 CSV 제외) 통과. `pytest --collect-only`는 `.venv`에 pytest 미설치로 실행하지 못함(별도 설치하지 않음).
- 다음 작업: **[전처리 세션(2-1) 재생성 트리거]** `data/signal_gap/rss_signal_gap_latest.csv`가 12-21 873건으로 갱신됐으므로 standard/high 재생성 시 신규 중국어·영문 센서 반영 가능. 신규 18종을 일상 기본 레인에 승격하려면 별도 승인 필요(현재는 명시 플래그 경유만).
- 주의할 점: ETtoday는 FeedBurner 의존성을 모니터링하고, HKFP·뉴톡·홍콩 공보는 피드당 상한을 유지. 관영·공식 소스만으로 Alert Level을 올리지 않음. 사용자 파일 `공부용/study_geopandas.ipynb`, `준기에게.md`는 미수정.

2026-12-21 [Kimi Code / 컨트롤타워 · 12-17~19 외부 세션 작업분 트랙별 통합 커밋 + push]
- 한 일: 12-17 파견 패키지 이후 외부 세션이 남긴 미커밋 변경을 소유 트랙별 8개 단위로 커밋(`2687269` 수집 → `4a070c2` 전처리 → `f3069f0` 검증 → `2593972` DB → `8928ce3` QA → `bc305ab` 포트폴리오 → `8187f5a` GIS·대시보드 → `316add4` 에이전트 인프라) 후 push.
- 검증: 변경 코드 전체 py_compile 통과, `test_evidence_contract.py` ALL PASS(33항목). handoff 없던 변경 2건은 내용 실측 후 소유 트랙에 편입 — `run_multi_judge_audit.py` NIM→재판관 주입(세션 3 과제 1과 일치), `spatial_risk_overlay.py` where_granular 소비(세션 2-1 요청 GIS 연계). `fetch_customs_korea_china.py` PERIOD_RANGES 자동 생성도 수집 트랙에 편입.
- 커밋에서 제외: `공부용/study_geopandas.ipynb`(개인 학습 노트 — 사용자 결정), `준기에게.md`(개인 메모, untracked 유지).
- 다음 작업: 사용자 승인 대기 6건 유지 — ① T9/T10 초안→§10.4.4 반영 ② Precision/Base Rate/Alert Rate 설계안 ③ TEST fixture cleanup --execute ④ MCP PG 전환(§3.4) ⑤ Stage 1 사람 검수 7/7 ⑥ S20 재기동(Tailscale 로그인).
- 바꾼 파일: 8개 커밋 단위 전부 + 본 블록.

2026-12-19 [Kimi Code / 전처리 세션 2-1 · Romance Scam 라벨 수정 + 12-17 재수집분 Standard/High 재생성 Handoff (커밋·push 미실시)]
- 한 일:
  1. **과제 1 (라벨 개선)**: `NOISE_KEYWORDS`의 `"romance"`(`\b` 단어경계 매칭)가 GovInfo 연방공법 "Romance Scam Prevention Act"(PLAW-119publ129)를 `entertainment_sports_noise`로 배제하던 문제 수정. `classify_article`에 `_legislation_title`(제목 내 `h.r./s. 숫자`·`public law`·종결 `act`) && `_is_official_or_wire_source` 가드 1개를 추가해 3개 연예·노이즈 배제 분기(제목 노이즈·noise>geo·noise_outweighs)에만 적용. 키워드 사전·임계값·다른 분기는 미변경. 이후 기존 공식 소스 관문을 거쳐 standard는 `official_source_bypass`로 보존.
  2. **과제 2 (재생성)**: 수집 세션(2)의 12-17 handoff에 올라온 **[전처리 세션(2-1) 재생성 트리거]** 확인 후 `bridge_preprocess_lanes.py` standard + high 실행 완료(총 715초, 산출물 `generated_at` 2026-12-17T12:50Z·12:54Z).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`(위 가드 1건), `data/automation/canonical_signals_latest.json`, `canonical_signals_high_purity_latest.json`, `preprocess_rejects_*_latest.json`, `preprocess_summary_*_latest.json` 6종, `AGENT_SYNC.md`. 수집기·DAG·DB·대시보드·`bridge_preprocess_lanes.py` 미수정.
- 확인한 것:
  1. `.venv` Python 3.13 `py_compile` + `--self-test` 통과(수정 전과 동일한 Rejects 3·Clusters 3). 단위 검증: 대상 공법 → standard `keep=True, official_source_bypass`, 일반 연예·로얄 웨딩 기사는 기존 `entertainment_sports_noise` 배제 유지. High-Purity에서는 하드 엔티티 부재로 `high_purity_missing_hard_entity` 배제(설계상 정상). 단 12-17 GovInfo 재수집 스냅샷(65건)에는 해당 공법 레코드 자체가 없음.
  2. **재생성 수치(GIS·대시보드·산식 참조용)**: 입력 **1,141건**(FAST 445·CONTEXT 551·OPINION 145·BASELINE_SENSORS 18).
     - **Standard**: 배제 349 → **498개 클러스터**(T1 59·T2 85, 다중출처 44, 교차언어 15, 멀티모달 199). `where_granular` **67건**, `event_thread_key`·`top_keywords` 전건. 커버리지: who 식별 **59.4%**, when-ISO **96.6%**, metrics **8.4%**(42/498).
     - **High-Purity**: 배제 880 → **102개 클러스터**(T1 29·T2 73, 멀티모달 42). `where_granular` **16건**. 커버리지: who 식별 **79.4%**, when-ISO **93.1%**, metrics **20.6%**(21/102).
     - 기존 대비(12-16 Standard 503 / High 88, 12-14 커버리지 metrics 4.7%/11.5%): metrics가 EDGAR XBRL 수치 요약 보존(45/45건 `$ billion` 형식)에 힘입어 **4.7%→8.4% / 11.5%→20.6%**로 개선. 전 클러스터 `verification_state="UNVERIFIED"`, `alert_level_set=false` 유지.
- 다음 작업:
  1. **[다운스트림 통보 — GIS 세션(5)·대시보드·산식 세션]**: canonical_signals가 Standard 503→**498**, High 88→**102**로 갱신됐고 `cluster_id`는 위치 순번이라 재배열에 주의. `where_granular`는 Standard 67·High 16개 클러스터에 존재 — GIS 대시보드(`spatial_risk_overlay.py`·`generate_dashboard_v2.py`) 재생성 및 대시보드 부제(현재 503/88) 갱신 필요.
  2. `bridge_preprocess_lanes.py`가 EDGAR `financial_metrics` 정형 필드를 직접 소비하도록 확장하면 기간(`start`~`end`)·공시 폼 태깅 가능(현재는 summary의 XBRL 텍스트만 추출 — 후속 선택 개선).
- 주의할 점: git tip `4625c68`(사용자 안내 `528337f`는 이전 커밋), 워킹트리에는 다른 세션(수집·DB·QA·GIS·대시보드) 미커밋 다수 병존 — 커밋 시 전처리 소유 파일(`preprocess_signals.py`·`data/automation/*`)만 선별할 것.

2026-12-17 [Kimi Code / 검증·QA 세션 6 · T9/T10 §10.4.4 작성안 + Precision 측정 설계안 + Stage 1 사전 점검 Handoff (문서·로그 전용, 코드 미수정)]
- 한 일:
  1. **과제1**: §10.4.4 표 T9/T10 행 작성안 초안 작성 — `docs/advisor_meeting/T9_T10_VALIDATION_PLAN_DRAFT_20261217.md`(별도 파일, VALIDATION_PLAN 본문 반영은 사용자 승인 대기). 근거: 코드 주석(`run_multi_judge_audit.py` L585–650 T9/T10 블록·`apply_escalation_triggers`)+`qa_rule_vs_judge_opinion_20261210.md` §3+`trigger_recheck_20261217.json`. KPI 롤업 고정·Gemma INVALIDATED 시 NIM 무시 원칙을 표 비고에 명시.
  2. **과제2**: Precision·Base Rate·Alert Rate 측정 설계안 1페이지 — `docs/advisor_meeting/PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md`. 경보 1건(RS-20261027143228) 기준: 발령 후보 pending 분리 계상, 분모 0은 "측정 대기 (N=0)" 표기 규칙, 축별 Alert Rate 월 50% 피로도 감시, T+7/T+30 후속 추적 레지스트리(3분류) 제안. BofA 비평 5가지에 대한 대응 매핑 포함.
  3. **과제3**: Stage 1 사전 점검 — `human_blind_review.py --status` 읽기 전용 확인(0/7·번복 0·`human_blind_reviews.json` 부재), 시트 7건 작성 대기 상태·11-13 스냅샷 기준 확인 → 착수 전 `--export` 재생성 권고(의견서 §3와 동일). 판정은 사람(사용자·랩) 몫.
  4. **로그 append-only 3건**: `VAL-20261217-01`(VAL-20261214-01 해소 — T9/T10 구현·재계산 6→7)·`VAL-20261217-02`(VAL-20261214-02 대시보드 표기 부분 해소 — 로더 verdict 매핑·fixture 판별은 잔존)·`VAL-20261217-03`(의견서 VAL-20261210-05/06의 로그 미등록 정정·ID 정합 기록, 06 잔여·05는 세션 3 과제 1번). `data/validation_backtest_log.csv`는 신규 판정 사안 없음으로 append 없음.
- 바꾼 파일: 위 초안·설계안 2종(신규), `data/false_alarm_missed_signal_log.csv`(append 3행, 원본 불변), `AGENT_SYNC.md`(본 블록+보드 행). 검증 스크립트·기존 라벨·커밋·push 미실시.
- 확인한 것: CSV 17컬럼 정합(26행 데이터 전부 통과), `--status` 읽기 전용. git HEAD `4625c68`(=origin/main, 깨끗하지 않음 — 다른 세션 미커밋 다수 병존, 비접촉).
- 다음 작업: ① 사용자 승인 시 T9/T10 초안을 VALIDATION_PLAN §10.4.4에 반영 + 세션 7 서사 문구 맞춤 ② Precision 설계안 승인 시 VALIDATION_PLAN §7에 분모 정의 행 반영(후속 추적 레지스트리 위치는 세션 4와 협의) ③ Stage 1 사람 검수 7/7(사용자·랩 — `--export` 후 시트 작성 또는 `--interactive`) ④ 세션 3: 라이브 4모델+NIM 감사 재실행으로 T9/T10 운영 확인·재판관 프롬프트 NIM 주입(VAL-20261210-06 잔여)·RS run 재생산.
- 주의할 점: `rule_vs_judge_kpi` 5/7·nhr 6→7은 모델 간 비교·감사 지정일 뿐 Human acceptance가 아니며, Stage 1 잠금 전 KPI 분모는 계속 0이다. 세션 2의 12-17 재수집(Congress·GovInfo·EDGAR·Bluesky)으로 전처리 2-1 재생성 트리거가 보드에 올라오면 Stage 1 시트의 입력 스냅샷도 갱신되므로, 그 경우 `--export` 재생성 후 착수 권고.

2026-12-17 [Kimi Code / 세션 10 AI 에이전트 인프라 · S20 엣지 상태·PC Discord 게이트웨이·MCP PG 전환 검토 Handoff (읽기 전용, 실행 없음)]
- **점검 1 — S20 울트라(Termux Ubuntu) 게이트웨이 생존 및 폰 수집기 최종 동기 시각**:
  - `git log --all --grep="data(edge)"` 및 `git log -1 -- data/phone_collector_status.json`: S20 자동 푸시(`data(edge)`)는 11-02(`0a45c12`) 3건이 마지막이며, `phone_collector_status.json`은 `75199fe`(11-12 17:56 KST, 8/8 SUCCESS, `git_sync.requested=false`) 이후 미갱신. `7c5b97d`(12-05 엣지 config 추가)·`140ce30`(11-20 수집기 10종 확장) 이후 S20 자동 푸시 이력 없음.
  - 12-05 스냅샷(`3513c6f` 12-05 20:57 KST, `semiconductor_market` receipt 12-05 11:49 UTC)은 PC 수동 수집·커밋이며 S20 산출물이 아님. 이후 GitHub Actions light lane(일 1회)과 세션 2의 PC 재수집(12-17)이 원격 데이터를 갱신해 왔으므로, 12-05 이후 엣지 정체는 폰 측 수집기 프로세스 중단(또는 git push 실패)일 가능성이 높으나 폰 단말 상태를 PC에서 직접 확인할 수 없음.
  - `tailscale status --json`: PC Tailscale `BackendState=NoState`, `Self.Online=false`(로그인 해제/미연결). `100.93.155.94:8022`, `100.119.112.88:22` TCP 3초 타임아웃. 로컬 `adb` 미설치로 **폰 측 실제 중단 원인(Android Doze/wakelock 해제/proot·프로세스 종료)은 Tailscale 재로그인 또는 폰 단말 직접 확인이 필요**함.
- **점검 2 — Discord 봇(헤륵메스#3484) 및 PC 게이트웨이 중복 실행 여부**:
  - `Get-CimInstance Win32_Process`(hermes/nousresearch/python/node 필터): PC에서 Hermes 게이트웨이·Desktop GUI 프로세스 **0건**(중복 실행 없음, 꺼져 있는 것이 정상). `Get-Process -Id 15112` 결과 없음 — `gateway_state.json`의 `pid=15112`·`state=running`은 11-13 잔여 stale 파일.
  - `%LOCALAPPDATA%\hermes\logs\gateway.log` 마지막 기록: `2026-11-13 20:49:45 [Discord] Connected as 헤륵메스#3484` 후 종료(11-16 S20 이관 시 정지 상태 유지). 시작프로그램(`Startup`)에도 `StartHermesGateway.lnk` 없음. PC 측은 개발 시에만 켜는 원칙과 일치하며 S20 봇 중복 접속 충돌 요인은 PC에 없음.
- **점검 3 — MCP MySQL→PG 전환 검토안(실행 안 함)**:
  - 산출물: `docs/handoff/MCP_PG_MIGRATION_REVIEW.md` (1페이지). `create_views.sql`·`postgres_schema.sql`·`migrate_mysql_to_postgres.py` 오프라인 대조로 **14개 뷰 이름 및 외부 SELECT 컬럼명·순서 14/14 일치** 확인. 도구 3종(`execute_sql`·`get_schema_info`·`get_table_sample`)의 방언 차이(`IFNULL`, `DATABASE()`, `JSON_EXTRACT`, `CHAR(36)` 패딩, `issue_key` 대소문자 구분에 따른 14행/13행 차이), `root` 쓰기 권한→PG 읽기 전용 롤 필요성, Docker 미기동 시 MCP 단절 경로 정리. S20 엣지 설정(`config/hermes_edge/config.yaml`)은 MCP 미사용이라 PC Hermes 설정만 전환하면 됨.
- **보안·금지 준수**: 유료 모델 호출 0건, Hermes 설정 파일 내용·토큰·키 출력/기록 0건(상태만 점검), Docker/DB 설정 변경 0건, 코드·DB 쓰기 0건. 커밋·push 미실시.
- **다음 작업**: ① 사용자가 PC Tailscale 로그인(또는 폰에서 `pgrep -af hermes`·`termux-wake-lock`·수집 로그 확인) 후 S20 생존 확정 및 재기동(수집 세션 2와 연계) ② MCP PG 전환 승인 시 `DATABASE_SETUP.md` §3.4·본 검토안 절차 실행(세션 4 협업).

2026-12-17 [Kimi Code / 세션 2 수집·파이프라인 · GovInfo/EDGAR 보강 및 4개 원천 재수집 Handoff]
- 한 일: (1) `fetch_govinfo.py`에 `--min-pub-date`(기본 `2024-01-01`) 추가 — `lastModified` 기준 조회 시 끌려오던 1926~2001년 소급 스캔 문서(12-05 기준 22건)를 차단해 브릿지 필터와 정합. (2) `fetch_sec_edgar.py`에 SEC XBRL `companyconcept`(`Revenues`/`RevenueFromContractWithCustomerExcludingAssessedTax`/`NetIncomeLoss` + 외국기업용 `ifrs-full:Revenue`) 연동 — 동일 공시 accession 내 최신 종료일·최단 기간(분기) 수치를 요약(`XBRL: Revenues $115.84 billion (2026-07-27~2026-10-25)`)과 `financial_metrics` JSON에 보존하고 `PACKET="A"`로 registry 정합 수정. (3) 4개 수집기에 `--limit`·`--dry-run` 추가 및 `raw_ref`·`canonical_url` 보강, 메인 체크아웃(`.env`)에서 4개 원천 재수집: Congress.gov 65건 / GovInfo 65건(구문서 21건 배제) / SEC EDGAR 45건(XBRL 수치 45/45, 100%) / Bluesky 65건(멀티미디어 13·외부카드 46).
- 바꾼 파일: `scripts/collection/{fetch_govinfo,fetch_sec_edgar,fetch_congress_gov,fetch_bluesky_public}.py`, `config/source_registry/government_sources.yaml`, `data/{govinfo,sec_edgar,congress_gov,bluesky_public}/*`, `AGENT_SYNC.md`. 커밋·push 미실시.
- 확인한 것: `py_compile`·YAML 파싱 통과, 4개 수집기 `--limit 3 --dry-run` 전부 `SUCCESS`(운영 파일 미기록), 실수집 영수증 4건 `SUCCESS`, `.env` 시크릿 값 산출물·영수증 노출 0건. 전처리기 `extract_quantitative_metrics` 직접 적용 시 EDGAR 45/45(100%)에서 `$ billion` 금액 수치 추출 확인(기존 요약 폰백만으로는 4.7%였음). 기본 파이프라인은 `--with-congress`/`--with-govinfo`/`--with-sec-edgar` 선택 경로 그대로 유지.
- 다음 작업: **[전처리 세션(2-1) 재생성 트리거]** 12-05에 멈춰 있던 FAST/OPINION 원시 입력이 12-17 스냅샷으로 갱신됨. `scripts/pipeline/bridge_preprocess_lanes.py` 재실행(`standard` 및 `high`)으로 canonical 신호를 재생성할 것. 참고: 현재 브릿지는 EDGAR `summary`만 전달하므로 XBRL 금액은 즉시 추출되며, 기간(`start`~`end`)·통화·공시 폼 등 정형 값이 추가로 필요하면 `sec_edgar_latest.json`의 `financial_metrics` 필드를 브릿지에서 선택적으로 소비 가능.
- 주의할 점: SEC 요청 시 `Accept-Encoding: gzip, deflate` 수동 지정은 SEC WAF 403("Undeclared Automated Tool")을 유발하므로 넣지 말 것(기본 `User-Agent` + `Accept: application/json` 유지). `SEC_EDGAR_USER_AGENT` 환경변수로 UA 재정의 가능. 수집기 단독 실행 시 GovInfo·Congress.gov·Bluesky는 전처리 노이즈 필터를 통과하지 못하는 제목이 다수라 클러스터 수는 브릿지 재실행 결과로 확인해야 함.

2026-12-17 [Kimi Code / 세션 7 발표·포트폴리오 · §6 12-17 기준 갱신 + T9/T10·톤검수 정정 반영 + 면접 Q&A 1개 추가 (문서 전용, 코드·커밋 미수행)]
- 한 일:
  1. `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md` §6 헤더를 2026-12-17 기준으로 갱신. 경보 stale 약 1,222시간(세션 4 handoff `1,221.8h`)·검증 감사 28건 실적재(advisory_history, 공식 KPI 분모 0)·생산자 파이프라인 메인 미포함 실측(`scripts/analysis/`에 `run_risk_scoring.py`·`alert_level_map.py` 없음 — `qwen/*` 병합 대상 아님) 명시.
  2. 검증단 문구 T1~T10으로 확장: T9(NIM `overstated`/`insufficient`)·T10(규칙↔재판관 불일치) 검수 지정 트리거(`d0769c8`), 오프라인 재계산 nhr 6→7·`VAL-20261214-01` 해소, KPI 롤업 5/7 유지. VALIDATION_PLAN §10.4.4 표 미갱신(grep T9/T10 무일치) 실측 → "승인 대기"로만 기술.
  3. 사람 검수 bullet에 대시보드 66.7% 카드 정정(2026-09 톤 표본 4/6, N=6, `2511f8c`·`VAL-20261214-02` 해소) 반영. "경보 품질 지표" bullet 신설 — 4/7 WARNING(57.1%)·3 보류(42.9%)는 Alert Rate 관찰 자료, Precision·Base Rate는 분모 0으로 산출 불가. GIS bullet에 멀티저지 표 부제 Standard 503 / High 88 자동 갱신(12-17) 추가.
  4. 면접 예상질문 1개 추가 — "사람 검수가 아직 0걍데 시스템 출력을 어떻게 신뢰하나요?" → `auto_accept=false`·T1~T10 검수 지정·불일치를 로그/큐로 드러내고 KPI 분모 0·`held_for_review`를 유지하는 "신뢰 전제가 아니라 검수 가능한 출력 + 명시적 미검수 상태" 답변 흐름.
  5. `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md` 스냅샷을 2026-12-17 기준으로 동일 갱신.
- 바꾼 파일: `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md`, `AGENT_SYNC.md`(본 블록). 코드·데이터·산출물 미수정, 커밋·push 미실시. `prof_kang_project/` 미접촉.
- 확인한 것(AGENT_SYNC 최신 handoff 항목별 대조): 경보 1건·`held_for_review`·stale 1,221.8h(12-17 세션 4)·28건 적재·advisory_history·분모 0 / T9·T10 정의·nhr 6→7·KPI 롤업 미변경(12-17 컨트롤타워)·66.7%→4/6 톤 표기·503/88(서브세션 5)·Stage 1 0/7(12-14 QA)·WARNING 4/7·보류 3/7(12-14 QA) — 전부 일치.
- 다음 작업(컨트롤타워): ① 사용자 승인 시 문서 2종 커밋 ② §10.4.4 표 T9/T10 반영 승인 시 서사 §6 "승인 대기" 문구 제거 ③ Stage 1 7/7·생산자 병합 시 §6 수치 재갱신.

2026-12-17 [Kimi Code / 세션 4 DB·검증 저장소 · 검증 CSV 실적재 + 로더 길이 버그 수정 + MCP 전환 검토안 (② fixture cleanup은 사용자 확인 대기)]
- 한 일:
  1. **① 실적재**: `docker ps`(`intl_postgres` healthy) 확인 후 `load_validation_audit.py` 실행 — PG·MySQL 각각 **28건 INSERT**(백테스트 6 + 오탐/미탐 22) + 기존 `human_tone_review` 1건 중복 스킵. 12-14의 20건에서 늘어난 이유는 `qwen/qa-review-20261123` 병합(`c15cc12`)으로 12-07·12-10 재검토 8건이 CSV에 추가됐기 때문. 재실행 dry-run은 `inserted=0, skipped_duplicates=29`로 멱등 확인.
  2. **실적재 중 발견한 버그 수정**: `from_error_log`가 `alert_level_at_time`(`확인 필요(INSUFFICIENT_EVIDENCE)` 28자)을 정규화 없이 넣어 `expected_alert_level VARCHAR(20)`에서 1차 INSERT가 롤백됨(부분 적재 0건). `load_validation_audit._normalize_alert_level()`를 3개 매퍼에 공통 적용(`고경보(CRITICAL)`→`CRITICAL`, 보류/비경보→`None` + 원문은 `rationale` 보존)하고 `append_validation_audits`에도 `expected_alert_level`·`audit_type` 길이 검증 추가. `test_evidence_contract.py` §8 회귀 추가(33항목 ALL PASS), e2e 양쪽 ALL PASS.
  3. **② fixture 재구성(확인 대기)**: `cleanup` dry-run으로 대상 확인 — `TEST-FIXTURE-20261010-00000001`(run id=4, 경보 id 6·7·8, 근거 6, 점수 9, gap 3, fixture 판정 3). `data_quality_audit`에 `is_dry_run=true` 기록됨. 삭제성 `--execute`는 사용자 지시에 따라 명령어를 먼저 제시하고 확인 대기.
  4. **③ MCP 검토안**: `docs/current/DATABASE_SETUP.md` §3.4에 MySQL→PG MCP 전환 선택지·권장 절차(읽기 전용 롤 + 병기 검증 후 MySQL 제거, `AGENTS.md` §3·`AI_AGENT_SESSION_PROMPT.md` §3-2 동반 갱신) 작성. 실전환은 별도 승인 대기.
- 바꾼 파일: `scripts/db/load_validation_audit.py`, `scripts/db/evidence_writer.py`, `tests/test_evidence_contract.py`, `docs/current/DATABASE_SETUP.md`, `AGENT_SYNC.md` + DB `alert_validation_audit`(+28행/백엔드), `data_quality_audit`(dry-run 감사 행). 커밋·push 미실시.
- 확인한 것: `check_evidence_layer.py` 양쪽 `validations_total=37`, `v_dashboard_current_alerts=1`·`v_alert_evidence_trace=6`·`v_signal_gap_trend=1`·`v_alert_validation_summary` PG 14/MySQL 13, 공식 뷰 fixture 누출 **0건**(`exclusion_ok=true`), 스키마 드리프트 0건. 28건은 모두 `RSS_RUSSIA`와 무관해 `advisory_history`로 분류되며 공식 KPI(`official_kpi_eligible=1`) 분모는 변동 없음(완료 사람 검수 0건).
- 다음 작업: ① 사용자가 ② `cleanup --execute → ensure → verify` 승인 시 실행 ② MCP PG 전환 승인 시 §3.4 절차 실행(세션 10 협업) ③ 운영 run stale(1,221.8h) 해소는 세션 3 생산자 파이프라인 이관 후.
- 주의할 점: `BT-2024-REDSEA-01`의 `accept→confirmed` 매핑과 `review_log.csv`의 `sample_backtest_01`(`example.com`) fixture 미필터(`Taiwan_Strait`)는 QA 지적(`VAL-20261214-02`)대로 남아 있으며, 이번 승인 범위(적재·fixture·MCP 검토) 밖이라 로더 의미 변경은 별도 지시 필요.

2026-12-17 [Kimi Code / 컨트롤타워 · 서브세션 3·5 병렬 파견 소비 완결 (T9/T10 트리거 + 대시보드 톤검수 라벨)]
- 한 일:
  1. **서브세션 3(검증 트리거)**: `evaluate_triggers()`에 T9(NIM 2차 감사 `overstated`/`insufficient` → 검수 지정, Gemma `unsupported`/`unverifiable_source_missing` 시 INVALIDATED 규칙과의 이중 규칙 방지로 NIM 판정 무시 + 근거 주석)·T10(규칙 롤업↔재판관 권고 불일치 → 검수 지정) 추가. KPI 롤업(`rule_recommended_decision`)은 §10.4.4 기준으로 변경하지 않고 triggers에만 반영 — `rule_vs_judge_kpi` 시계열 비교 가능성 유지. NIM·재판관 산출 후 governance에 병합하는 `apply_escalation_triggers()` 신설, region별 `nim_escalated_verdict`·`judge_recommended_decision` 필드 추가(기존 스키마 병존).
  2. **오프라인 재계산 검증**(`tests/recheck_triggers_20261217.py`, 모델 호출 0): 기존 `multi_judge_audit_latest.json`로 7개 권역 재계산 — 기존 T1~T8과 0건 불일치, **US_Policy_Tech nhr false→true(T10)** · Middle_East `[T8]→[T8,T9,T10]` · Russia·China T9 추가, nhr 6→7. `VAL-20261214-01` 사례 해소 확인.
  3. **서브세션 5(대시보드)**: "사람 검수 일치율 66.7%" 카드·§10.4 인접 타일을 "톤 분류 표본 검수 일치율 (4/6, 2026-09 tone_review_log, N=6) — 조기경보 Stage 검수 성적과 별개"로 정정(수치·분모는 DB 뷰 동적 계산 유지). PG backend 재생성(v_dashboard_current_alerts 1건), 멀티저지 표 부제가 Standard 503/High 88로 자동 갱신. `VAL-20261214-02`의 대시보드 표기 요청 해소.
- 바꾼 파일: `scripts/validation/run_multi_judge_audit.py`, `tests/recheck_triggers_20261217.py`(신규), `data/validation/trigger_recheck_20261217.json`(신규), `scripts/dashboard/generate_dashboard_v2.py`. 커밋 2건(`d0769c8`·`2511f8c`).
- 확인한 것: py_compile 3종 통과, 재계산 스크립트 PASS, index.html 라벨 grep 확인. output/dashboard 산출물은 gitignore 대상.
- 미해결·문서 제안: `VALIDATION_PLAN.md` §10.4.4 표에 T9/T10 행 추가 필요(코드와 표 불일치 — 문서 갱신은 별도 승인); NIM 판정의 재판관 프롬프트 주입(`VAL-20261210-06` 연계)은 미구현; GIS 타일(12-09 spatial 스냅샷)은 `--prototype-refresh` 전체 경로 실행 시 갱신 권장.
- 다음 작업: ① 사용자 승인 시 §10.4.4 표 T9/T10 문서 반영 ② 차기 라이브 감사(4모델+NIM 재실행)에서 T10 발동으로 KPI 불일치 2건이 검수 큐에 자동 편입되는지 운영 확인 ③ 세션 4 승인 대기 4건(DB) · Stage 1 사람 검수 7/7.

2026-12-14 [Kimi Code / 검증·QA 세션 6 · Stage 1 게이트·Precision/Alert Rate·증거 적재 정합 점검 Handoff (코드 미수정)]
- 한 일:
  1. Stage 1 블라인드 검수(`human_blind_review.py --status`): **0/7 권역 잠금** 유지. `pending_blind_review_stage1.csv` 7건 미작성, `pending_backtest_review_stage1.csv` 10건 중 `BT-2026-TWN-02`만 12-07 QA open-review(`stage1_locked=false`)로 기록.
  2. Precision / Base Rate / Alert Rate 관점 점검: 12-10 다자간 감사 스냅샷(11-13 분석분)에서 7개 권역 중 4개(`Russia`·`China`·`Middle_East`·`United_States_Policy_Tech`)가 `WARNING`(지점 경보율 57.1%), 3개가 `INSUFFICIENT_EVIDENCE`(보류 42.9%). 4개 WARNING이 모두 동일 점수 69.7(gap 85.0·다양성 2·커버리지 53.3)로 괴리 지표에 수렴하며, 완료된 사람 경보 검수 분모는 **0건**이므로 Precision/Base Rate는 아직 산출 불가(주장 금지).
  3. 과장 표현 점검: 최신 커밋(`f23ba20`·`b70b93f`)과 `EXPERT_VALIDATION_REPORT.md`는 금지어 준수. 다만 `output/dashboard/index.html` 상단·하단 카드의 **"사람 검수 일치율 66.7% (4/6)"**는 9월 `tone_review_log` 톤 검수 뷰(`v_human_in_the_loop_audit`) 수치로, §10.4 멀티저지 표 바로 위에 배치되어 조기경보 검수 성적(0/7)으로 오인될 위험. 또한 해당 표 부제는 전처리 건수가 11-20 스냅샷(Standard 419/High 63)으로 남아 있음(12-14 재생성분은 401/79).
  4. `load_validation_audit.py collect_rows()` 읽기 전용 점검(DB 쓰기 없음): `BT-2024-REDSEA-01`(확인 필요 수용·placeholder URL)이 `confirmed`로 매핑되고, `review_log.csv`의 `sample_backtest_01`(`example.com`)이 `Taiwan_Strait` 키로 fixture 필터를 통과해 `human_tone_review` 1건으로 매핑됨. `pending_backtest_review_stage1.csv`는 기본 적재 소스에 미포함.
- 바꾼 파일: `data/false_alarm_missed_signal_log.csv`(append-only 2행: `VAL-20261214-01` 재판관/NIM 불일치 트리거 누락 `false_alarm_candidate`, `VAL-20261214-02` 로더 매핑·fixture·대시보드 표기 `evidence_gap`), `AGENT_SYNC.md`(본 블록+보드 행). 코드·기존 라벨 덮어쓰기·커밋·push 없음.
- 확인한 것: CSV 17컬럼 정합성 확인, 기존 행 불변. 로컬 HEAD `1d09da7`은 `origin/main` 대비 behind 2이며 다른 세션의 미커밋 파일은 비접촉 유지.
- 다음 작업: (1) 사용자·랩의 Stage 1 사람 검수 7/7(`--interactive` 또는 CSV 작성 후 `--reveal`), (2) 검증/LLM 세션의 NIM 2차 판정·재판관 불일치 트리거 보강, (3) DB/QA 세션의 로더 `INSUFFICIENT_EVIDENCE` 수용 verdict 구분·fixture 판별 보강(승인 후), (4) 대시보드 세션의 66.7% 카드에 "구 톤 분류 검수(9월, N=6)" 라벨·분모 명시.
- 주의할 점: `rule_vs_judge_kpi` 5/7 일치는 모델 간 비교일 뿐 Human acceptance가 아니며, Stage 1 잠금 전까지 KPI 분모는 0으로 유지.

2026-12-14 [Kimi Code / DB·검증 저장소 · 듀얼 백엔드 점검 + `--backend`·중복 방지 정합 수정 Handoff]
- 한 일:
  1. Docker `intl_postgres`(PG16+pgvector) healthy 및 MySQL 8.0.46(3306) 응답 확인 후 `check_evidence_layer.py`·`manage_test_fixtures.py status/verify`를 양쪽 백엔드에서 실행.
  2. `evidence_writer.py`·`load_validation_audit.py` CLI에 `--backend {postgres,mysql}` 추가(문서와 불일치 해소), `save_scoring_run`·`append_validation_audits` 결과와 CLI 출력에 실제 `backend` 포함.
  3. `append_validation_audits` 중복 검사가 `source_key` 도입 전 `source_key IS NULL` 행도 필드 일치로 걸러낸다(기존 `human_tone_review` 1건 재적재 방지).
  4. `db_conn.py`의 평문 PG 비밀번호 기본값(`intl_pg_password_2026`) 제거 → `.env` 필수화, `DATABASE_SETUP.md` §4·§5.0.1 갱신.
- 바꾼 파일: `scripts/db/db_conn.py`, `scripts/db/evidence_writer.py`, `scripts/db/load_validation_audit.py`, `tests/test_evidence_writer_e2e.py`, `docs/current/DATABASE_SETUP.md`, `AGENT_SYNC.md` (커밋·push 미실시).
- 확인한 것: `py_compile` 통과, `test_evidence_contract.py` 30항목 ALL PASS, `test_evidence_writer_e2e.py` **ALL PASS (postgres, mysql)** 각 22항목(스크래치 DB 삭제 확인). 공식 뷰 실측: 양쪽 운영 run 1건(`RS-20261027143228-3f787bb6`, `RSS_RUSSIA` CRITICAL `held_for_review`, 근거 15), `v_dashboard_current_alerts` 1·`v_alert_evidence_trace` 6·`v_signal_gap_trend` 1, `v_alert_validation_summary` PG 6/MySQL 5(`Taiwan_Strait`/`taiwan_strait` 표기 차이). fixture 공식 뷰 누출 0건. `load_validation_audit --dry-run` 양쪽 `mapped=21 → inserted=20, skipped_duplicates=1`.
- 다음 작업(사용자 승인 대기): ① dry-run 통과한 검증 CSV 20건(백테스트 6 + 오탐/미탐 후보 14) 실제 적재 여부 ② 라이브 TEST fixture 재구성(`cleanup --execute → ensure → verify`, 점수 9→4·`config_hash` 헥스 정합) ③ 운영 run 1,145.7시간 경과(stale) → 분석 세션 최신 run 생성 ④ `AGENTS.md` §3·MCP MySQL→PG 전환 검토.
- 주의할 점: 운영 DB 쓰기·삭제 0건. 다른 세션 미커밋 파일(`scripts/automation/*` 등) 미접촉. `check_evidence_layer.py` exit 1은 위 stale·fixture 정의 차이·`issue_key` 대소문자 경고 때문이며 스키마 드리프트는 0건.

2026-12-14 [Kimi Code / 발표·포트폴리오 문서화 · 피벗 서사 현행화 + 현재 상태 사실 기준 앵커 추가 (문서 전용, 코드·커밋 미수행)]
- 한 일:
  1. `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`에 「### 6. 현재 상태 — 2026-12-14 AGENT_SYNC 기준 사실」 신설. 예측→조기경보 피벗 스토리 흐름(권장 흐름 1~5) 뒤에 발표용 사실 앵커를 붙임:
     - 공식 경보 1걼 `RS-20261027143228-3f787bb6`(`RSS_RUSSIA`·CRITICAL·score 83.70·근거 15건)이나 `held_for_review` 상태·2026-10-27 이후 미갱신(11-30 점검 기준 약 34일 경과). 산식→증거 계층 자동 쓰기 파이프라인(`run_risk_scoring.py`·`alert_level_map.py`)은 전용 브랜치 미병합 → "자동 발령 완성" 표현 금지 명문화.
     - tev1 동결 백테스트 10건 일치 5/불일치 5, 불일치 5건은 단일 검수자 잠정 판정(revise 2·accept 3, `single_reviewer_provisional`). 검증단 로컬 4모델(tev1·gemma2·nemotron-3-nano·mistral) 전수 감사 오류 0건·`auto_accept=false`, 규칙-모델 일치 5/7(12-10 기준). tev1 일치율·모델 합의율 ≠ 사람 검수 합격 명시.
     - 사람 검수: Stage 1 잠금 0/7, §10.4.7 완료 게이트 0건(공식 KPI 분모 0). 검수 CLI·Stage 1 시트·절차서는 구축됨. 소규모 표본 검수 일치율 60%는 프롬프트 개선 근거일 뿐 최종 신뢰도 아님. 오탐 3·evidence_gap 4(`VAL-20261123-01~07`) 로그 축적 중.
     - Precision·Base Rate·Alert Rate 중심 경보 품질 지표 재정립은 12-10 교수님 피드백(BofA 비평) 후 검토 중, 미결정.
     - GIS는 12-09 지오코딩 노이즈 보정·대시보드 인터랙티브 지도(Leaflet·PyDeck) 연동 완료, 보조 신호 전용 프로토타입.
  2. 동문서 「표현 원칙」의 미완료 예시를 현행으로 갱신(deepseek-r1 비교·GIS 운영 검증 → Stage 1 0/7·생산자 파이프라인 미병합·BofA 지표 재정립 미결정).
  3. `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md`에 「현재 사실 상태 스냅샷 (2026-12-14, AGENT_SYNC 기준)」 추가 — 서사 문서와 동일 수치로 과장 금지 앵커 부여.
- 바꾼 파일: `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md`, `AGENT_SYNC.md`(본 블록). 코드·데이터·산출물 미수정. `prof_kang_project/` 미접촉(세션 8 관할).
- 확인한 것: 모든 수치는 본 보드 상단 + 11-30·12-10·12-14 handoff 및 12-09 GIS 보드 행에서 인용. 운영 run 재생산 불가·CSV 0행 등 이미 기록된 쟁점도 서사에 "완성"이 아니라 "감사 가능한 1건 기록" 수준으로만 기술.
- 다음 작업(컨트롤타워): ① 사용자 승인 시 문서 2종 커밋 ② Stage 1 7/7 잠금·생산자 병합·BofA 지표 재정립 결정 시 본 섹션 수치 갱신 ③ 세션 8(`prof_kang_project/`) 발표 PPT·보고서 산출 시 본 스냅샷을 사실 출처로 인용.

2026-12-14 [Kimi Code / 전처리 세션 2-1 · GIS 세부 거점·공급망 사전·Congress/GovInfo 브릿지 미커밋분 검증 및 재생성 Handoff]
- 한 일:
  1. 12-10 미커밋으로 남아 있던 전처리 코드 diff 전수 검토: `GRANULAR_LOCATIONS` 27개 거점(팹·항만·에너지터미널·정책수도, 위경도 포함) → `where_granular`, `event_thread_key`(`THRD::{actor}::{action}::{target}::{loc}`), `top_keywords` 추가, 배터리·곡물 7개국어 사전 및 5W1H `target` 규칙 보강.
  2. `bridge_preprocess_lanes.py` FAST 레인에 `data/congress_gov/congress_gov_latest.json` 및 `data/govinfo/govinfo_latest.json`(2024년 이전 발행본 필터) 로더 연결 확인.
  3. 코드 추가 수정 없이 검증 및 Standard/High-Purity 산출물 재생성 수행(다른 세션 소유 파일 미접촉, commit/push 미실시).
- 바꾼 파일: `data/automation/canonical_signals_latest.json`, `canonical_signals_high_purity_latest.json`, `preprocess_rejects_*_latest.json`, `preprocess_summary_*_latest.json`, `AGENT_SYNC.md` (검토 대상 코드: `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`).
- 확인한 것:
  1. Python 3.13.15 `.venv`에서 `preprocess_signals.py --self-test` 통과.
  2. Standard: 원시 1,093건 → 402건 배제 / 401개 클러스터(`where_granular` 76건, `top_keywords`·`event_thread_key` 401건, `UNVERIFIED`·`alert_level_set=false` 유지).
  3. High-Purity: 885건 배제 → 79개 클러스터(기존 74건 대비 배터리·곡물 사전 보강분 +5건, `where_granular` 16건). 전체 소요 약 379초, 피크 메모리 경량.
- 다음 작업:
  1. GIS 세션(`scripts/analysis/spatial_risk_overlay.py`, ANTIGRAVITY 소유)에서 `where_granular` 좌표를 `macro_region_centroid`와 구분해 소비하도록 연계 검토.
  2. 컨트롤타워에서 origin behind 2 정리 후 전처리 분(`preprocess_signals.py`·`bridge_preprocess_lanes.py`·`data/automation/*`) 선택 커밋 여부 결정.
- 주의할 점: `scripts/collection/*`, `dags/*`, DB DDL, 대시보드 미수정. Congress/GovInfo 레인은 공식 문서 신호일 뿐 단일 출처 경보 격상 근거로 사용 금지.

2026-12-14 [Kimi Code / 컨트롤타워 · 지정 문서 6종 + BofA 피드백 인수인계서 정독 및 우선순위 조율 (읽기 전용, 코드·커밋 미실시)]
- 한 일: `PROJECT_CONTEXT.md`·`AGENT_SYNC.md`(상단+최신 handoff)·`README.md`·`docs/current/PROJECT_PLAN.md`·`docs/current/VALIDATION_PLAN.md`·`docs/SESSION_PROMPTS.md` + `20261210_bofa_early_warning_feedback.md`·`PROF_KANG_DIRECTION_REASSESSMENT_HANDOFF_20261210.md` 정독. 조율 판단 아래 최종 메시지에 보고.
- 확인한 것: 로컬 tip `1d09da7`, origin 대비 **behind 2**(일일 light collection 자동 커밋). 워킹트리 dirty = 12-10 handoff 기록분 그대로(수정 10·untracked 3). 사용자 결정 대기: ① Precision/Base Rate/Alert Rate 중심 검증 체계 재정립 여부 ② 미커밋 정리·pull·push 지시 ③ Stage 1 사람 검수(0/7) 일정.
- 다음 작업: 사용자 결정 수령 시 → 미커밋 소유 세션 확인(전처리 분) → 세션 6/3/8 파견 계약 작성. 완료 영역(수집·LLM·DB·대시보드)은 유지보수 파견만.

2026-12-10 [ANTIGRAVITY (강송희 교수님 세션) → Qwen Code / 컨트롤타워 · 강송희 교수님 피드백 기반 조기경보 방향성 재검토 인수인계 (로컬 전용, GitHub 미반영)]
- 배경: 강송희 교수님으로부터 안광섭 교수 글(INLEVEL9 제382호, BofA BRI 버블 지표 비평)과 함께 *"조기 경보 시스템의 의미를 생각해보는데 도움이 되기 바란다"*는 피드백 수신. 사용자는 즉시 보고서 작성보다 **프로젝트 방향성·조기경보의 의미 재검토**를 우선하기로 결정하고 컨트롤타워에 인수인계 요청.
- 한 일 (로컬 반영, commit/push 미실시):
  1. `prof_kang_project/feedbacks/20261210_bofa_early_warning_feedback.md` 작성 — BofA 한계(재현율 편향·기저율/정밀도 분모 누락·45% 과잉 경보·In-sample 임계값·고유특성 혼동) 및 우리 프로젝트 적용 원칙 정리.
  2. `prof_kang_project/README.md` Action Item #3 등록.
  3. `docs/handoff/PROF_KANG_DIRECTION_REASSESSMENT_HANDOFF_20261210.md` 작성 — 컨트롤타워용 방향성 재검토 핵심 논점 5가지 및 후속 액션 인수인계.
- 컨트롤타워 확인 필요:
  - Precision / Base Rate / Alert Rate(경보 점등 비율) 중심 검증 체계 재정립 여부.
  - 기존 로컬 미커밋(`scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/*` 6종, `준기에게.md`) 정리 및 GitHub 푸시는 사용자 지시 전까지 보류.

2026-12-02 [Qwen Code / 컨트롤타워 · A 배치(정리·통합 큐) 실행: QA 산출물 커밋 확보 + 메인 dirty 조사 + 보드 stale 정정]
- 한 일:
  1. **quick-elm QA 산출물 커밋 확보**: 9일간 미커밋이던 검수 append를 `qwen/qa-review-20261123` 브랜치( worktree `.qwen/worktrees/quick-elm-eb96ff`)에 커밋 `59698bb` — `data/validation_backtest_log.csv` 5행(revise 2·accept 3, `single_reviewer_provisional`·open review 명시) + `data/false_alarm_missed_signal_log.csv` 7행(VAL-20261123-01~07, false_alarm 3·evidence_gap 4, recheck 2026-12-07). 12행 원문은 보드 11-23 QA 블록의 주장과 1:1 일치 실측 확인.
  2. **메인 미커밋 6파일 조사(읽기 전용)**: `scripts/analysis/analyze_signal_gap.py`(+24/−17, Ollama 컨텍스트 4096→2048·`import time` 등 LLM 메모리 최적화) + `data/us_signals/*` 4종·`signal_gap_analysis.json` — `data/us_signals` 최종 커밋이 11-13(`3df4468`)이므로 12-01 이후 어딘가가 LLM 레인을 실행·수정한 것으로 추정. **소유 세션 확인 전까지 비접촉·미커밋 유지.**
  3. **보드 정정 2건**: `dashboard/ui in-progress(09-28)` → `review-needed`(마지막 커밋 11-27 실측, 미커밋 없음), `critic-ablation` 줄 → 코드 반영 `2cfcaf5` 실측 근거 보충. 모두 ANTIGRAVITY 소유 행은 닫지 않고 사실만 갱신.
- 바꾼 파일: `quick-elm-eb96ff`의 CSV 2종(위 브랜치), `AGENT_SYNC.md`(본 블록+줄 2, `qwen/orchestration-20261122` @ ee1fd5e 위).
- 확인한 것: 두 QA CSV는 `0f70658..origin tip` 사이 상류 변경 0건 → 통합 병합 충돌 없음. quick-elm의 `bridge_preprocess_lanes.py` 미커밋은 `6ebf28d`로 이미 상류 반영된 중복이라 커밋에서 의도적 제외(해당 worktree에만 잔존, 버려도 됨).
- 통합 큐(사용자): `git merge --no-ff qwen/qa-review-20261123`(QA 데이터) + `qwen/orchestration-20261122`의 신규 커밋(보드 정정·handoff — `cb5ec88`까지의 문서 분은 11-27 통합 `0d809e1`로 이미 반영됨) → push.
- 다음 작업(B 잔여): Stage 1 사람 검수 7/7 착수(사용자·랩) → deepseek-r1 재설치 승인 → 보고서·감사 재갱신(11-20 전처리+11-30 증거계층 후 최신화) → AGENTS.md §3 PostgreSQL 반영 → Bluesky/Mastodon·Manifold 연계.

2026-11-30 [Qwen Code / DB·검증 저장소 · 증거 계층 PostgreSQL 이관 + evidence-contract-v1 브랜치 정리 Handoff]
- 한 일:
  1. **동기화·커밋**: worktree HEAD가 `b1a0250`(detached)에서 8커밋 뒤처져 있어, 11-23 작업분을
     `qwen/db-evidence-contract-20261130` 브랜치에 커밋(`955994a`) 후 `0d809e1` 위로 rebase
     → `2b797b8`. 충돌은 `AGENT_SYNC.md` 1건이었고 보드 행·handoff를 양쪽 모두 보존으로 해결.
     AGENTS.md §4.3 규약(qwen/* 커밋 → 사용자 쪽 merge)에 따라 **merge·push는 하지 않음**.
  2. **증거 계층 4종 PG 이관**: `evidence_writer.py`·`check_evidence_layer.py`·
     `manage_test_fixtures.py`·`load_validation_audit.py`를 `scripts/db/db_conn.py` 경유
     **PostgreSQL 우선·MySQL 폴백**으로 전환. 방언은 헬퍼로 흡수 —
     `insert_returning_id`(PG `RETURNING id` / MySQL `lastrowid`), `json_cast`(`::jsonb`),
     `schema_filter`(`current_schema()` / `DATABASE()`), `binary_collate`(`"C"` / `utf8mb4_bin`),
     `IFNULL`→`COALESCE`, LIKE 이스케이프를 `'!'`로 통일(백슬래시 규칙 차이 제거).
     `check_evidence_layer.py`·`manage_test_fixtures.py`에 `--backend postgres|mysql` 신설.
  3. **e2e 양쪽 검증**: `tests/test_evidence_writer_e2e.py`를 백엔드 파라미터화 —
     PG는 `postgres_schema.sql` 전체 실행, MySQL은 `build_database.create_schema`+`create_views.sql`로
     스크래치 DB를 각각 만들고 쓰기·중복 run_key 거부·중간 실패 롤백·`local_key` 연결·
     `source_key` 멱등·단일 출처 CRITICAL 거부·KPI 뷰 범위를 검증한 뒤 삭제.
  4. **문서**: `DATABASE_SETUP.md` 제목·§3(PG 원천/MySQL 폴백/§3.3 방언 차이표)·§4(`.env` 11키,
     폴백 경고, worktree `.env` 주의)·§5.0.1(커맨드·쓰기 대상 주의)·§5.0.2(양쪽 실측) 개편.
     `EVIDENCE_WRITER_CONTRACT.md`에 백엔드 중립성 명시, §2 `issue_key` 바이트 일치 요구,
     §9 merge 체크리스트 갱신(`db_conn` 통일·방언 교체·양쪽 DDL 쌍관리), §10에 대상 서버 명시 규칙.
- 확인한 것: `py_compile` 6파일 OK / `tests/test_evidence_contract.py` ALL PASS(30) /
  `tests/test_evidence_writer_e2e.py` **ALL PASS (postgres, mysql)** 각 21항목 /
  `manage_test_fixtures.py verify` 양쪽 `ok:true`·`ops_exclusion_ok:true` /
  `load_validation_audit.py --dry-run`(PG) 정상, `--ensure-schema`는 "already present"로 무변경.
  스크래치 DB 2종은 모두 삭제 확인. **운영 데이터 쓰기·삭제 없음**(읽기 전용 점검만).
- 실측 발견:
  * PG 컨테이너 `intl_postgres`(pgvector 0.8.0-pg16) healthy, `PostgreSQL 16.10`, 39테이블·14뷰.
    MySQL 8.0.46도 3306에서 병행(45테이블·14뷰). 두 서버 증거 계층 내용은 현재 동일.
  * **`v_alert_validation_summary`가 PG 6행 / MySQL 5행** — PG는 대소문자를 구분해
    `Taiwan_Strait`(톤검수)·`taiwan_strait`(백테스트)를 분리 집계. MySQL `utf8mb4_unicode_ci`는 합침.
    → PG에서는 `issue_key`가 바이트 단위로 일치해야 조인·집계가 붙는다(계약 §2에 반영).
  * PG `CHAR(36)`은 Python으로 가져올 때 오른쪽 패딩을 유지(`=` 비교는 패딩 무시라 SQL은 안전) →
    표시·비교 지점에서 `strip()` 처리.
  * **psycopg3는 파라미터가 있는 쿼리에서 리터럴 `%`를 `%%`로 요구** — `manage_test_fixtures.py`의
    `v_dashboard_current_alerts` fixture 조회 1건이 이 때문에 PG에서 실패하던 것을 수정(실버그).
  * 11-23에 라이브 MySQL에 적용했던 뷰 개정(`audit_scope`·`official_kpi_eligible`·분모 제한,
    `v_regression_test_fixture_*`, `source_key`)이 `postgres_schema.sql`에도 이미 존재 →
    이관 시 라이브 정의를 가져간 것으로 보임. 다만 **저장소 MySQL `create_views.sql` 쪽은
    이번 브랜치에 커밋되기 전까지 유실 위험**이었음(이제 커밋됨). 앞으로 뷰 변경은 양쪽 동시.
  * 증거 계층 상태(양쪽 동일): 운영 `scoring_runs` 1건 `RS-20261027143228-3f787bb6`
    (`RSS_RUSSIA` CRITICAL `held_for_review`, score 83.70, 근거 15), **807시간(약 34일) 경과**,
    fixture 공식뷰 노출 0, 근거 없는 경보 0, `source_key` 없는 검수 1/9.
  * 미해결 유지: 운영 run 생산자(`run_risk_scoring.py`·`alert_level_map.py`)는 여전히 미병합
    (`87a9bef`·`1f0afc0`·`d043c80` 모두 메인 미포함), `validation_backtest_log.csv`·
    `false_alarm_missed_signal_log.csv` 0행(DB의 `frozen_backtest` 4건 재생산 불가),
    라이브 TEST fixture 정의 차이(점수 9 vs 4, `config_hash` 비헥스).
- 다음 작업:
  1. **컨트롤타워**: `qwen/db-evidence-contract-20261130`(`2b797b8` + 이번 커밋)를
     `git merge --no-ff` → `py_compile` → `origin` push. worktree의 `.env`는 메인에서 재복사했음
     (`DB_BACKEND`·`POSTGRES_*` 6키 추가분 반영, git 추적 제외).
  2. **보안**: `db_conn.py`의 `POSTGRES_PASSWORD` 평문 기본값을 빈 값으로 바꾸고 `.env` 필수화 권장
     (`DATABASE_SETUP.md` §4에 기록).
  3. **대시보드 세션**: ① PG를 읽고 있는지(폴백 여부) 확인, ② `scored_at` 807시간 경과를
     데이터 기준 시각으로 노출, ③ KPI는 `official_kpi_eligible=1` 행만,
     ④ `issue_key` 표기 통일 전까지 `v_alert_validation_summary` 행 수를 이슈 수로 해석 금지.
  4. **분석·LLM 세션**: 계약 §8 매핑표로 payload 생산 → `--validate-only` → `--dry-run` →
     쓰기(결과 `backend=postgres` 확인). merge 시 §9 체크리스트 6항목.
  5. **검증 QA**: 백테스트 CSV 재기록 또는 로더의 JSON 기준 이전 확정, Stage 1 사람 검수 진행
     (현재 완료 0/42 → `alert_validation_audit`에 넣을 행이 없음).
  6. 정리거리: `stash@{0}`에 **남의 미커밋 수정**(`scripts/pipeline/bridge_preprocess_lanes.py`
     stray-slash)을 보존해둠 — upstream `6ebf28d`가 이미 고친 내용이라 적용 불필요, 확인 후 drop.
     `.git/worktrees/keen-fox-d128b0/rebase-merge` 잔여 디렉터리가 남아 있음(rebase는 정상 완료,
     git 동작 영향 없음) — 삭제가 정책상 차단되어 `git rebase --quit` 또는 수동 삭제 필요.

2026-11-23 [Qwen Code / DB·검증 저장소 · 증거 계층 입력 계약 확정 (evidence-contract-v1) Handoff]
- 한 일:
  1. **입력 계약 확정** — `docs/current/EVIDENCE_WRITER_CONTRACT.md` 신설. LLM·산식 결과가
     `evidence_writer` 한 트랜잭션(점수·경보·근거·판정)으로 들어오는 유일한 입구를 규격화:
     JSON 엔벨로프 필드/어휘, 산식 표시→DB `alert_level` 매핑표(`관찰`·`확인 필요`는 경보 미생성),
     신호 구성요소 `signal_family`/`metric_name` 구분, 생산자 매핑표, merge 체크리스트.
  2. **계약 강제** — `evidence_writer.validate_payload()`가 DB에 닿기 전에 거부: 36자 초과
     `run_key`(CHAR(36) 조용한 잘림), `sha256:` 접두사 `config_hash`(64칸 잘림),payload 밖을
     가리키는 `risk_score_ref`/`alert_local_key`, 알 수 없는 필드명, 근거 0건 경보,
     `source_url`·`evidence_quote` 없는 경보, **출처 2개 없는 CRITICAL**(§5·단일 출처 확정 금지).
     같은 이슈에 `raised`+`level_changed`가 오면 검수 판정이 마지막 이벤트에 붙던 오연결을
     `local_key`로 해소. `append_validation_audits`는 `source_key` UNIQUE로 재적재를 건너뛴다.
     커밋 후 뷰 조회 실패는 쓰기 실패가 아니므로 `committed=true` + `views_error`로 분리.
     CLI: `--validate-only`(DB 없이 검사, 분석 세션 CI용)·`--emit-sample`·`--ensure-schema`.
  3. **검증 감사 연동** — `load_validation_audit.py`에 `pending` 소스 신설
     (`data/pending_human_review.csv`, `data/validation/pending_blind_review_stage1.csv`) +
     §10.4.7 완료 게이트(5항목·`reviewer_decision`·시점·`stage1_locked`) 구현, 소스별
     입력 행 수/미충족/fixture를 보고. 원본 CSV는 비수정. LLM 검증단 출력(tev1·gemma2 등
     직교 축)은 `alert_validation_audit`에 넣지 않는다고 못박음(다수결 오독 방지).
  4. **공식 뷰 점검·개정** — `v_alert_validation_summary`가 백테스트성 advisory 행으로도
     `alert_precision_pct=100.0`을 내놓던 함정 수정(라이브에서도 3건이 100%로 표시 중이었음):
     `audit_scope`/`pending_review_count`/`scored_review_count`/`official_kpi_eligible` 추가하고
     정밀도 분모를 alert_linked 완료 판정으로 제한. 회귀 뷰 2종(`v_regression_test_fixture_*`)을
     `create_views.sql`에 편입(라이브에만 있던 드리프트), `build_database.py` DDL에
     `alert_validation_audit.source_key` 추가(라이브엔 있었으나 DDL엔 없던 컬럼).
     사용자 승인 후 라이브에 `create_views.sql` 적용(데이터 무변경, 행 수 1/6/1/5 동일 확인).
  5. **점검 자동화** — `scripts/db/check_evidence_layer.py` 신설(읽기 전용): run 인벤토리·
     뷰 행 수·신선도·fixture 누출·스키마/뷰 드리프트·근거 없는 경보·`issue_key` 표기 변형을
     보고하고 경고 시 exit 1. 회귀: `tests/test_evidence_contract.py`(30 assertions, DB 불필요),
     `tests/test_evidence_writer_e2e.py`(스크래치 DB에서 쓰기·롤백·멱등·뷰 검증 후 삭제).
- 바꾼 파일: 위 항목의 스크립트·뷰·DDL, `docs/current/EVIDENCE_WRITER_CONTRACT.md`(신규),
  `docs/current/DATABASE_SETUP.md` §5.0.1·§5.0.2, `AGENT_SYNC.md`.
- 확인한 것: 계약 회귀 30/30 PASS, e2e 21/21 PASS(스크래치 DB 생성→검증→삭제, 운영 DB 미사용),
  `manage_test_fixtures.py verify` ok·`ops_exclusion_ok` true, 뷰 적용 전후 공식 뷰 행 수 동일.
  운영 데이터는 한 줄도 쓰지·삭제하지 않았음(CREATE OR REPLACE VIEW만 실행).
- **실측 상태(2026-11-23 점검)**: 운영 `scoring_runs` **1건** = `RS-20261027143228-3f787bb6`
  (이슈 1개 `RSS_RUSSIA`, CRITICAL, `held_for_review`, score 83.70, 근거 15, gap 85.0, evidence_coverage 73.3%).
  공식 뷰 4개 모두 실제 운영 행 있음(v_dashboard_current_alerts 1행). 단 **실행 시각이 639시간 전**.
  이 run을 만든 생산자 `scripts/analysis/run_risk_scoring.py`+`alert_level_map.py`는
  브랜치 `cursor/llm-scoring-pipeline-c1e8`에만 있고 현 브랜치에 없어, 현재 브랜치로는
  운영 run을 재생산할 수 없는 상태.
- 다음 작업 (컨트롤타워 배분 필요):
  1. **대시보드 세션 통보** — ①`v_dashboard_current_alerts`에 운영 행이 생김(이슈 1개·CRITICAL).
     카드에 `scored_at`(2026-10-27 14:32 UTC)을 "데이터 기준 시각"으로 반드시 노출하고 639시간
     경고를 표시할 것. ②`v_alert_validation_summary`를 쓰려면 `official_kpi_eligible=1` 행만
     KPI로(백테스트·톤검수는 advisory_history, precision NULL). ③Alert Level은 뷰에서 재계산 금지.
  2. **분석·LLM 세션** — `run_risk_scoring.py`가 본 계약 §8 매핑표에 맞는 payload를
     생성하도록 연결하고 merge(§9 체크리스트). 산식·임계값은 LLM 세션 소유라 DB 세션에서 건드리지 않음.
     `--validate-only`를 먼저 통과시킨 뒤 `--dry-run` → 커밋 순서로.
  3. **검증 QA 세션** — `validation_backtest_log.csv`·`false_alarm_missed_signal_log.csv`가
     **0행**인데 DB에는 `frozen_backtest` 4건이 남아 있어 출처가 재생산 불가(§12의 10건은
     `scripts/validation/backtest_tev1.py`에 하드코딩). CSV에 재기록하거나 로더를 JSON
     (`data/tev1_backtest_results.json`) 기준으로 이전 확정 필요. 사람 5항목 검수는
     35+7건 중 완료 0건 → Stage 1 검수 진행이 선행.
  4. **fixture** — 라이브 TEST fixture가 이 저장소 정의와 다름(점수 9 vs 4,
     `config_hash='sha256:test-fixture-config'` — 비헥스라 계약 §2 위반). 사용자 판단으로
     현행 유지·handoff 기록만 함. 재구성 시 `cleanup --execute → ensure → verify`(삭제성 DB 작업).
  5. `issue_key` 표기 통일 — `Taiwan_Strait`/`taiwan_strait`, `RSS_RUSSIA`/권역명 `Russia`처럼
     같은 주제 다른 키가 조인을 조용히 끊는다(점검 스크립트가 경고). 레지스트리 기준 표기 확정 필요.

2026-11-22 [Qwen Code / 컨트롤타워 · 다중 세션 분업 → 컨트롤타워+서브세션 파견 운영모델 전환]
- 한 일:
  1. `docs/current/CONTROL_TOWER_ORCHESTRATION.md` 신규 작성 — 독립 챗세션+MD 보드 조율의 실제 비용(보드 썩임·파일 충돌 사후 발견·handoff 전파 지연)을 진단하고, 컨트롤타워 1세션이 `create_sub_session`으로 트랙 작업을 파견하는 프로토콜(파견 단위 선택표, 7블록 파견 프롬프트 계약, 동시 파견/스코프 규칙, 소비 루프 8단계) 정립.
  2. 보드 성격 전환: `AGENT_SYNC.md`는 세션 간 실시간 조율판이 아니라 **컨트롤타워만 발행하는 결과 기록**이 됨. 서브세션은 커밋·보드 수정 금지.
  3. `docs/SESSION_PROMPTS.md`의 역할 1~10은 유지하되, 사람이 복사해 새 세션을 여는 용도에서 **파견 프롬프트의 원본 재료**로 재정의(헤더에 전환 안내 추가).
  4. `PROJECT_CONTEXT.md` Recommended Reading Order·Current Planning Documents에 신 프로토콜 등록.
- 바꾼 파일: `docs/current/CONTROL_TOWER_ORCHESTRATION.md`(신규), `docs/SESSION_PROMPTS.md`, `AGENT_SYNC.md`, `PROJECT_CONTEXT.md`.
- 확인한 것: 문서 전용 변경, 코드·데이터 미수정. 외부 도구(Cursor/ANTIGRAVITY) 세션 병존 기간엔 §A/§B 규약 그대로 유효.
- 다음 작업: 실제 트랙 작업부터 컨트롤타워 파견 체제로 운영 → 잘 맞으면 SESSION_PROMPTS 공통 규칙에 기본화 반영 → 희망 시 `agent_tasks` MySQL 큐로 보드 기계화(후속).

2026-11-23 [ANTIGRAVITY / Validation·QA · LLM 검증단 보강(규칙 롤업 KPI·NIM 저비용 필터·외부 전송 고지) Handoff]
- 한 일:
  1. **[우선순위 2]** `scripts/validation/generate_expert_review_report.py`에 `--nim-escalate` 실행 시 프롬프트가 외부 API(NVIDIA NIM)로 전송된다는 한계 고지 콜아웃 추가.
  2. **[우선순위 3]** `scripts/validation/run_multi_judge_audit.py`에 `derive_rule_recommended_decision()` 추가 — `T1~T8` 트리거 기반 `rule_recommended_decision`을 결정론적으로 유도하고 `rule_vs_judge_kpi`(일치/불일치 건수)를 출력 JSON에 기록 (`auto_accept=false` 유지).
  3. **[우선순위 4]** `should_escalate_to_nim()` 저비용 필터 추가 — `gemma2`가 이미 `unsupported` 또는 `unverifiable_source_missing`으로 판정한 건(`SCHEMA_OR_CALL_ERROR` 제외)은 외부 NIM 호출을 생략(`skipped_by_gemma_filter`)해 에스컬레이션 빈도를 절감.
- 미수행 / 승인·환경 확인 필요:
  - **[우선순위 1]** `deepseek-r1:7b`(~4.7 GB) 재설치 및 `nemotron-3-nano:4b` vs `deepseek-r1:7b` 7개 권역 대조 실험 미실행 (규칙상 대량 다운로드 전 사용자 승인 필요 + 현재 `c:\Users\홍준기\Desktop\international-analysis` 디렉터리 부재로 `run_command` 쉘 실행 차단 상태).
  - 보고서 재생성(`generate_expert_review_report.py`) 및 `py_compile`/실측 재실행도 정션 복구 후 실행 필요.
- QA 관할 이관 사항 (본 세션 미수정):
  - `calculate_alert_assessment` 산식의 `signal_gap` 가중치 검토 제안 및 `TEST` fixture 분리 처리는 QA 관할로 이관.

2026-11-23 [Qwen Code / 검증·QA · tev1 불일치 검수 + 검증단 보강 역검수(상호 검증 방향 A 첫 기록) Handoff]
- 한 일:
  1. **tev1 불일치 5건 검수 판정**을 `data/validation_backtest_log.csv`에 append — revise 2건(`BT-2026-UKR-02`·`BT-2024-TWN-01`: PARTIALLY_CONFIRMED 상태에서 고경보 과배정), accept 3건(`BT-2024-REDSEA-01`·`BT-2026-USCN-02`: 판단 보류 가드레일 작동 확인, `BT-2026-ALLY-02`: 산식 NORMAL 수용). 전부 `single_reviewer_provisional`·open review(모델 출력 열람 후 판정, 눈가림 미적용) 명시 — §10.4.3 블라인드 절차의 대체물이 아니며 랩 검수의 참고 감사 기록.
  2. **오탐 후보 3건 + evidence_gap 4건**(`VAL-20261123-01~07`)을 `data/false_alarm_missed_signal_log.csv`에 append-only 기록(open, recheck 2026-12-07). 핵심: tev1 CROSS_VERIFIED 과민, 산식 gap 과배정 후보 2건, placeholder URL(`t.me/s/osint_sample`), frozen_date↔URL 날짜 불일치(`BT-2022-UKR-01`), 섹션 레벨 URL 6/10건, 검수 로그 TEST-FIXTURE 혼입. 미탐 후보는 사후 공개 정보만으로 판정 불가하여 이번 배치에 없음(§6 준수).
  3. **ANTIGRAVITY 검증단 보강 역검수 — 전 항목 실측 통과**:
     - 비판관 대조(우선 1): git 히스토리 `e77c31e`의 deepseek 실행본(generated_at 2026-11-13T19:42Z) vs 11-18 nemotron 실행본을 권역별 `input_snapshot_id` 동일성 확인 후 대조 — 전체 일치 4/7, WARNING 4권역 일치 4/4, 불일치 3건 전부 근거 공백 보류 권역(deepseek overstated 2+schema_error 1 vs nemotron supported 3). 보고 수치와 완전 일치. 재설치 없이 히스토리 데이터로 수행한 방식 인정.
     - NIM 고지(우선 2): `generate_expert_review_report.py:88` 문구 존재 확인. 산출물(MD/DOCX) 재생성은 미수행(정션 환경 이슈) — **부분 완료**로 기록.
     - 규칙 롤업(우선 3): `derive_rule_recommended_decision` 로직 검토 + 11-18 감사 JSON 대조 — 일치 4/불일치 3, 권역별 상세(Latin_Am rule=revise vs judge=reject, Middle_East·US_Policy_Tech rule=reject vs judge=revise) 보고와 동일.
     - gemma 필터(우선 4): `should_escalate_to_nim` 실제 함수 호출 대조 — NIM 대상 2건(Russia·China), 생략 5건(unverifiable_source_missing 3+unsupported 2) 보고와 동일.
     - `py_compile` 2종 통과, QA 소유 CSV 5종 메인 체크아웃 미수정 확인(git status).
- 검증 메모(비차단):
  1. 규칙 롤업이 T1 단독 불일치를 `accept_candidate`로 분류 — T1은 §10.4.4 사람 검수 강제 트리거이므로 KPI 보고 시 `needs_human_review=true`와 반드시 병기(오독 방지).
  2. ANTIGRAVITY 역제안(근거 공백 시 LLM 호출 없이 결정론적 `insufficient`)은 방향 동의 — 구현 시 모델 판정과 규칙 판정의 provenance 필드 구분 필수.
  3. 보드 정정 제안: ANTIGRAVITY 행(`critic-ablation-and-rule-kpi`)의 "우선 1 실측 실행 대기" 표현은 stale — 대조는 히스토리 데이터로 완료, 재설치만 보류 상태이므로 행 설명 갱신 권장.
- 게이트 충족 보고: Stage 1 잠금 **0/7**, §10.5 스키마 완료 검수 **0건**(fixture 제외) → §7 KPI 분모 0. tev1 10건·검증단 일치율을 Human acceptance로 보고 금지 유지. `sample_backtest_01`(review_log, 헤더 컬럼 수 불일치)·`sample_pending_01`(pending_human_review) fixture 행은 삭제 승인 대기 — 미실행.
- 바꾼 파일: (worktree `quick-elm-eb96ff`) `data/validation_backtest_log.csv`·`data/false_alarm_missed_signal_log.csv` / (메인 체크아웃) `AGENT_SYNC.md` 본 블록+보드 행.
- 다음 작업(컨트롤타워): 두 트리 변경 통합 커밋(메인=검증 스크립트 2종+보드, worktree=QA CSV 2종) → 정션 복구 후 보고서 재생성·감사 재실행 → Stage 1 7/7 잠금(랩, 절차서 따름) → fixture 분리 승인 → 산식 gap 가중치 검토는 산식 소유 세션으로 이관(QA·LLM 세션 변경 금지).

2026-11-23 [Qwen Code / 컨트롤타워 · 첫 병렬 파견 배치(D1·D2·D3) 소비 완결]
- 한 일:
  1. **D2 대시보드 갱신**: `prototype_data.py`에 전처리 세밀화 소비 로더(`load_canonical_refinement`·`build_event_tuple_evidence`·`format_event_metrics`) 신설, HTML·Streamlit에 5W1H 커버리지 타일(who/when-ISO-8601/extracted_metrics)과 High-Purity 근거 표 추가. 표시 전용이며 Risk Signal Score·Alert Level 산식 미연결, 결측은 '확인 필요' 처리(VALIDATION_PLAN §8 준수).
  2. **D1 검수 절차서**: `docs/advisor_meeting/STAGE1_BLIND_REVIEW_PROCEDURE.md` 1장 — Stage 1 5항목 작성→잠금→Stage 2 개방 절차와 경로 A(`--export`/`--reveal`)·B(`--interactive`) 선택 트레이드오프 명문화. 현재 Stage 1 잠금 0/7.
  3. **D3 문서 정합**: SESSION_PROMPTS 기준일/스냅샷·역할 1 우선순위·권장 병렬을 11-22 라이브 상태 기준으로 갱신(보드 handoff 근거 매핑 확인).
- 바꾼 파일: `scripts/dashboard/prototype_data.py`, `scripts/dashboard/generate_dashboard_v2.py`, `scripts/dashboard/streamlit_dashboard.py`, `docs/advisor_meeting/STAGE1_BLIND_REVIEW_PROCEDURE.md`(신규), `docs/SESSION_PROMPTS.md`, `AGENT_SYNC.md`. 커밋 4종(`7b7830f`·`9d78ff9`·`8662e2f` + 보드).
- 확인한 것: 서브세션 산출 diff 전량 리뷰, `py_compile` 3종 통과, `output/dashboard/index.html` 11-22 21:06 재생본 산출 확인(산출물은 gitignore 대상). `human_blind_review.py --status`는 읽기 전용.
- 다음 작업: Stage 1 사람 검수 7/7 잠금(사용자·랩, 절차서 따름) → D2 스트리프트 실기동 확인 → Bluesky/Mastodon·Manifold 외부 피드백 연계 → 원하면 stale 보드 줄(`in-progress dashboard/ui 09-28`) 정리.
- 주의: `git fetch`가 고아 worktree 관리 디렉터리(`.git/worktrees/keen-pine-df1a27`) 삭제를 물어보며 멈춤 — 메인 체크아웃에서 `git worktree prune` 직접 실행 필요(자동 모드에서는 차단됨).

2026-11-20 [ANTIGRAVITY / preprocessing · 전처리 세밀화 고도화 (텍스트 정제·페르시아어 분리·수치 추출·중복 병합) Handoff]
- 한 일:
  1. 텍스트 정제 고도화(`clean_text_fine`): 유니코드 방향 제어문자(`\u200f` 등), 선행 장식 이모지, URL 잔여물 및 제목 끝 언론사 바이라인(`- Metrópoles`, `- CSIS | ...` 등) 제거.
  2. 다국어 5W1H 추출 강화 & 오탐 가드레일: 페르시아어(`fa`) 분리, 페르시아/러시아/포르투갈어·싱크탱크 행위자 규칙 보강으로 High-Purity 행위자 미상률 22.7% → 6.3% 축소. `RECOVERY_OR_REOPENING` 가드레일로 사고 복구 기사의 물리 공격 오탐 차단.
  3. 토픽 드리프트 방지 & 중복 병합: 해협 단독 기사 간 교차 오병합 차단, 동일 헤드라인 시간창 확장으로 `Panama canal` 중복 클러스터 통합.
  4. 시점(`when`) ISO-8601 UTC 표준화 및 정량 수치(`extracted_metrics`) 추출기 신설 (금액, 비율 %, 선박/물량/공정 단위).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `data/automation/canonical_signals_latest.json`, `data/automation/canonical_signals_high_purity_latest.json`, `AGENT_SYNC.md`.
- 확인한 것: `--self-test` 통과, 933건 입력 기준 Standard 419개 / High-Purity 63개 클러스터 정제 완료.

2026-11-18 [ANTIGRAVITY / Validation·QA · `mistral:7b` 재판관 도입 및 연구실·Bluesky 전문가 검증 보고서 구축 Handoff]
- 한 일:
  1. **생성·검증 모델 계열 완전 분리**: 분석/번역 모델(`qwen2.5:7b`, `exaone3.5:7.8b`, `llama3.1:8b`)과 독립 검증단을 분리하고, 로컬 Ollama에 `mistral:7b`(4.4 GB)를 설치해 **재판관(`presiding_judge`)**으로 연동 (`scripts/validation/run_multi_judge_audit.py`).
  2. **7개 권역 4모델 순차 감사 완결**: `tev1:latest` ➔ `gemma2:9b` ➔ `nemotron-3-nano:4b` ➔ `mistral:7b` 실행 결과 스키마/호출 오류 0건 (`reject_candidate` 1건, `revise_candidate` 6건, `auto_accept=false`).
  3. **사람 블라인드 검수 연동 (`human_blind_review.py`)**: Stage 1에서는 `mistral:7b` 판결문도 마스킹하고 `stage1_locked=true` 이후 Stage 2에서만 공개하도록 보완.
  4. **전문가·커뮤니티 이중 검증 보고서 생성기 (`scripts/validation/generate_expert_review_report.py`)**: 지도교수님·연구실 대학원생 Stage 1 블라인드 검수지 + Stage 2 AI 감사 대조 부록 + Bluesky 연계 프로토콜을 담은 `docs/advisor_meeting/EXPERT_VALIDATION_REPORT.md` 및 `EXPERT_VALIDATION_REPORT_A4.docx` 생성.
- 바꾼 파일: `scripts/validation/run_multi_judge_audit.py`, `scripts/validation/human_blind_review.py`, `scripts/validation/generate_expert_review_report.py`, `data/validation/multi_judge_audit_latest.json`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT.md`, `docs/advisor_meeting/EXPERT_VALIDATION_REPORT_A4.docx`, `AGENT_SYNC.md`.
- 다음 작업: 연구실 교수님·대학원생 Stage 1 블라인드 검수 진행 및 Bluesky·Mastodon·Manifold 무료 API 외부 피드백 채널 연계.

2026-11-16 [ANTIGRAVITY / agent-ops · Hermes Agent S20 울트라(Termux Ubuntu) 24/7 모바일 이관 완료]
- 한 일:
  1. 노트북 이동성·전원 오프 제약을 해소하기 위해 24/7 상시 엣지 노드인 갤럭시 S20 울트라(`proot-distro` Ubuntu 26.04)에 `hermes-agent` + `discord.py` 설치 및 이관 완료.
  2. Google AI Studio 무료 티어 할당량 정밀 검증: `gemini-3-flash-preview`(일 20회/503 과부하)에서 프로덕션 대용량 무료 쿼터(일 1,500회/분당 30회, 100만 토큰)를 제공하는 `gemini-3.1-flash-lite`(+ `gemini-3.5-flash-lite` fallback)로 최종 확정.
  3. Termux 수집기 폴더(`/data/data/com.termux/files/home/international-analysis`)를 Ubuntu 홈(`~/international-analysis`)으로 심볼릭 링크 연동하여 수집기 상태(`data/phone_collector_status.json`) 조회 및 원격 실행 기반 확보.
  4. Discord 봇 토큰 중복 접속 방지를 위해 PC 게이트웨이 정지 상태 유지 확인.
- 바꾼 파일: PC `C:\Users\홍준기\AppData\Local\hermes\config.yaml` / `.env` / `SOUL.md`, S20 Ultra `~/.hermes/*`, `AGENT_SYNC.md`.
- 다음 작업: 노트북은 개발/대시보드/DB 작업 시에만 켜서 `git pull` 후 활용, 상시 관제·수집은 S20 울트라에서 24/7 무중단 운영.

2026-11-16 [ANTIGRAVITY / Validation·QA · §10.4.3 블라인드 사람 검수 CLI 및 Notion 검증 페이지 구축 Handoff]
- 한 일:
  1. `scripts/validation/human_blind_review.py` 구현:
     - `VALIDATION_PLAN.md` §10.4.3 규약(Stage 1 모델 출력 완전 마스킹 ➔ `stage1_locked=true` 잠금 ➔ Stage 2 3모델 결과 공개 및 번복 시 `human_final_*` 분리 기록)을 따르는 CLI(`--export`, `--interactive`, `--reveal`, `--status`) 구축.
     - `data/validation/pending_blind_review_stage1.csv` 7개 권역 Stage 1 블라인드 검수 시트 추출 완료 (현재 잠금 `0/7`).
  2. Notion 허브(`international-analysis 프로젝트`) 하위에 `🛡️ 검증 단계 (Validation Stage)` 전용 페이지 신설 (`417de224-b441-81b0-bdb9-e8975a4eb81b`).
  3. `scripts/validation/run_multi_judge_audit.py`에 `--critic-model` (`CRITIC_MODEL`, 기본 `nemotron-3-nano:4b`) 선택 인자 반영.
- 바꾼 파일: `scripts/validation/human_blind_review.py`, `data/validation/pending_blind_review_stage1.csv`, `scripts/validation/run_multi_judge_audit.py`, `AGENT_SYNC.md`.
- 다음 작업: `human_blind_review.py --interactive --reviewer jungi` 또는 `pending_blind_review_stage1.csv` 작성 후 `--reveal`로 7개 권역 사람 검수 완료.

2026-11-14 [ANTIGRAVITY / Validation·QA · §10.4 다자간 직교 검증단 구현 및 실측 감사 완결 Handoff]
- 한 일:
  1. `scripts/validation/run_multi_judge_audit.py` 구현:
     - `VALIDATION_PLAN.md` §10.4 규격에 따라 `tev1:latest`(단계·산식 마스킹), `gemma2:9b`(근거 충실도), `deepseek-r1:7b`(추론·비약 비판) 3심제 직교 감사를 16GB RAM 순차 로딩(`keep_alive="15s"` 배치 + 모델별 명시적 언로드)으로 실행.
     - 빈 근거(`evidence_phrases=[]`) 권역에 대해 `gemma2`가 결정론적 `unverifiable_source_missing`을 반환하도록 정제.
  2. `backtest_tev1.py` 10/10 동결 백테스트 정상 완결(일치 5건 / 불일치 5건) 및 `data/signal_gap/signal_gap_analysis.json` 7개 권역 실측 감사 완료:
     - `Middle_East`: `gemma2`가 아랍어 `E-02`(시리아 경제)를 이란으로 연결한 오류를 `unsupported`(`T2`)로 적발, `deepseek-r1`도 `scope_leap` 확인(`invalidated_by_unsupported_fact=true`).
     - `United_States_Policy_Tech`: `gemma2`가 여권 발급 동의서(`E-01`)를 `unsupported`(`T2`)로 적발, `deepseek-r1`도 `scope_leap` 적발.
     - `China`: `gemma2` `partial`(`E-01` 튀르키예-이스라엘 성명 맥락 누락), `deepseek-r1` `overstated`(`missing_bridge`) → `T3, T4, T5`.
     - `Russia`: `gemma2` `supported`, `deepseek-r1` `overstated`(`scope_leap`) → `T4`.
- 바꾼 파일: `scripts/validation/run_multi_judge_audit.py`, `data/validation/multi_judge_audit_latest.json`, `data/tev1_backtest_results.json`, `AGENT_SYNC.md`.
- 확인한 것: Ollama 순차 실행 OOM 없이 완주, 모든 권역 `auto_accept=false` 및 `needs_human_review=true` 트리거 정상 기록.
- 다음 작업: 적발된 `Middle_East`·`United_States_Policy_Tech`·`China` 근거 추출 필터 보강 또는 QA Stage 1 블라인드 검수 적재.

2026-11-13 [ANTIGRAVITY / llm-analysis · LLM 3-Tier 분석 & 결정론적 경보 산식 파이프라인 재분석 완결 Handoff]
- 한 일:
  1. 사용자 지침에 따라 독립 검증단(tev1/Gemma/DeepSeek)을 QA 세션으로 분리 보존하고, 순수 분석 및 경보 산정 파이프라인(Stage 1 + Stage 2 + 산식) 실행 완료:
     - Stage 1 (Qwen 2.5:7b): 다국어(러시아어·아랍어·중국어 등) 원문 인용 및 공식-독립 프레이밍 괴리 추출 (4개 주요 권역 신호 괴리율 85.0/100 도출).
     - 결정론적 경보 산식(calculate_alert_assessment): 신호 괴리(40%) + 자료량(25%) + 출처 다양성(20%) 결합 평가 ➔ 4개 권역(러시아, 중국, 중동, 미국 정책기술) '경보(WARNING)' 판정 및 3개 권역(중남미, 일본, 글로벌무역) '확인 필요(INSUFFICIENT_EVIDENCE)' 보류 가드레일 정상 작동.
     - Stage 2-A (EXAONE 3.5:7.8b): 한국 공급망·외교안보 관점의 한국어 헤드라인 및 전문 브리핑 4건 생성.
     - Stage 2-B (Llama 3.1:8b): 글로벌 싱크탱크 스타일의 영문 헤드라인 및 Executive Summary 4건 정제.
  2. 최신 분석 결과물 `data/signal_gap/signal_gap_analysis.json` 생성 및 무결성 검증 완료.
- 바꾼 파일: `data/signal_gap/signal_gap_analysis.json`, `AGENT_SYNC.md`.
- 확인한 것: Ollama 로컬 모델 순차 호출 정상 완료, 4개 권역 69.7점 '경보' 및 3개 권역 환각 차단 '확인 필요' 정상 기록 확인.
- 다음 작업: Session 6(Validation and QA) 세션에서 §10.4 기준에 따른 3심제 직교 감사(tev1, Gemma 2, DeepSeek-R1) 수행 또는 HTML 대시보드 재생성 연동.

2026-11-13 [ANTIGRAVITY / preprocessing · 5W1H 정형 이벤트 튜플 추출 및 ISO-639 다국어 라벨링 엔진 구현 Handoff]
- 한 일:
  1. 텍스트마이닝·자연어처리(NLP) 연계 5W1H 이벤트 튜플 추출기(`extract_event_tuple`) 구현:
     - 비정형 기사 본문/제목에서 행위자(`who`), 행위(`action`), 대상(`target`), 장소(`where`), 시점(`when`), 공급망 영향(`supply_impact_tags`), 위협 심각도(`threat_severity`: CRITICAL_DISRUPTION, HIGH_DISRUPTION 등)를 정밀 정형화하여 `canonical_signals` 스키마에 통합.
  2. ISO-639 다국어 감지 및 라벨링 엔진(`detect_language_detailed`) 구현:
     - 유니코드 스크립트(한글 ko, CJK한자 zh, 가나 ja, 아랍어 ar, 키릴 ru) 및 라틴 기능어(fr, de, es, pt, en)를 통한 고속·경량 10개 언어 라벨링.
     - 클러스터별 주 언어(`primary_language`), 감지된 언어군(`detected_languages`), 다국어 교차 보도 여부(`is_cross_lingual`) 메트릭 산출.
  3. 전체 818건 원시 수집 데이터에 대해 Standard 및 High-Purity 모드 전처리 파이프라인 완결:
     - Standard: 818건 -> 355개 클러스터 (10개 언어 감지, 교차언어 클러스터 6건, 치명적 위협 6건).
     - High-Purity: 818건 -> 66개 핵심 클러스터 (6개 언어 감지, 치명적 위협 4건).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/canonical_signals_latest.json`, `data/automation/canonical_signals_high_purity_latest.json`, `data/automation/preprocess_*_latest.json`, `AGENT_SYNC.md`.
- 확인한 것: `--self-test` 성공 통과, Standard 및 High-Purity 정상 종료 (exit code 0), 호르무즈 유조선 피격 사건 5W1H 팩트 튜플 추출 실증 검증 완료.
- 다음 작업: 하류 세션(LLM 분석 및 대시보드)에서 정형 튜플을 소비하여 팩트 요약 브리핑 및 교차언어 가중치 반영.

2026-11-12 [ANTIGRAVITY · Hermes Agent 인프라 구축 및 AI 에이전트 전담 세션 분리 Handoff]
- 한 일: 
  1. Hermes Agent 0.19.0 및 Discord 봇(헤르메스#3484) 게이트웨이 연동 완료 (아이패드 디스코드 원격 관제).
  2. 로컬 MySQL(localhost:3306, international_analysis 45개 테이블) MCP 서버(uvx mysql_mcp_server) 연동 및 조회 도구 3종 검증 완료.
  3. Groq 무료 티어(7,000 ITPM 한도) 호환을 위한 시스템 프롬프트 및 도구 경량화(16,130 토큰 -> ~4,500 토큰 축소, 28개 미사용 도구 제거).
  4. 다중 모델 벤치마크 및 특성 정리 (Groq qwen3.8-27b / gpt-oss-120b 분당 토큰 제한 분석, Google Gemini Flash 100만 컨텍스트 무제한 대안 확보).
  5. AI 에이전트 인프라·운영 업무 전담 세션 분리를 위한 인수인계 문서(`docs/current/AI_AGENT_SESSION_PROMPT.md`) 및 세션 프롬프트(`docs/SESSION_PROMPTS.md` §10) 신설.
- 바꾼 파일: `docs/current/AI_AGENT_SESSION_PROMPT.md`, `docs/SESSION_PROMPTS.md`, `AGENTS.md`, `AGENT_SYNC.md`, `SOUL.md`, `config.yaml`.
- 확인한 것: Discord 봇 정상 로그인, Hermes Desktop 게이트웨이 기동, MySQL MCP 7개 도구 등록, Groq/Gemini 한국어 요약 200 OK.
- 다음 작업 (AI 에이전트 전담 세션 10에서 진행): 
  1. Groq 분당 토큰 한도(7,000 TPM) 병목 없는 대화 환경을 위해 Gemini Flash(100만 TPM) 또는 모델 튜닝 확정.
  2. 디스코드에서 자연어로 전체 수집기 실행 및 MySQL 쿼리 호출 시나리오 안정화.
- 주의할 점: Hermes Desktop GUI 실행 중 터미널에서 `hermes gateway run` 중복 실행 시 포트 충돌 주의. 유료 과금 모델 사용 금지.

2026-11-12 [ANTIGRAVITY / agent-ops · Hermes 추론 엔진 고지능화(Gemini 3 Flash) 및 게이트웨이 무장애 최적화]
- 한 일:
  1. Groq 무료 티어(분당 7,000 ITPM 한도)로 인한 225초 지연 및 429/413 연쇄 장애, 세션 자동 리셋 문제를 해결하기 위해 기본 추론 엔진을 `gemini-3-flash-preview` (Google AI Studio 무료 티어, 100만 토큰 컨텍스트 및 100만 TPM)로 전면 교체 (`config.yaml`).
  2. Fallback 모델 체계 정비: 1차 `gemini-3.1-flash-lite`, 2차 로컬 Ollama `qwen2.5:7b`로 완전 무과금 고지능 다중화.
  3. `SOUL.md` 페르소나 전면 고도화: 단순 2줄에서 벗어나 프로젝트 핵심 지식(OSINT 조기경보 시스템) 및 사용자의 "진행 현황/상태" 질문 시 `AGENT_SYNC.md`와 `PROJECT_CONTEXT.md`를 즉시 1회 확인하여 3단계로 명쾌하게 브리핑하도록 전담 가이드 장착.
  4. 윈도우 특수 장치 버그 파일(`nul`) 영구 제거 (Hermes 자동완성 relpath 크래시 차단).
  5. 기존 좀비 게이트웨이 종료 및 신규 백그라운드 게이트웨이(PID: 8780) 무장애 기동 검증 완료 (`Model context warmed: gemini-3-flash-preview -> 1048576 tokens`, `Discord connected as 헤르메스#3484`).
- 바꾼 파일: `C:\Users\홍준기\AppData\Local\hermes\config.yaml`, `C:\Users\홍준기\AppData\Local\hermes\SOUL.md`, `nul` 삭제, `AGENT_SYNC.md`.
- 확인한 것: Discord 게이트웨이 정상 연결 확인, Google AI Studio 공식 API 연동 통과.
- 다음 작업: 디스코드/데스크톱에서 체감 속도 및 답변 퀄리티 검증, 수집/전처리 Cron 스케줄러 자동화 설계.

2026-11-10 [Cursor Agent / preprocess · standard 전처리 재실행]
- 한 일: 오늘 갱신된 RSS·Bluesky 등 원시 795건에 대해 `bridge_preprocess_lanes.py --purity-mode standard` 재실행. 노이즈·저관련 223건 배제 후 373개 canonical 클러스터 산출(Tier-1 32 / Tier-2 56 / 멀티모달 129·첨부 171). high-purity 산출물은 기존 최신 유지.
- 바꾼 파일: `data/automation/canonical_signals_latest.json`, `data/automation/preprocess_rejects_latest.json`, `data/automation/preprocess_summary_latest.json`, `AGENT_SYNC.md` (+ 워킹트리에 있던 high_purity automation 산출물도 함께 동기화).
- 확인한 것: 배제 사유 low_geopolitical_relevance=195, entertainment_sports_noise=10, ad_or_soft_section=11. 해협·반도체 태그 정상. Alert Level 미설정·UNVERIFIED 유지.
- 다음 작업: 낡은 Telegram/local_opinions/Reddit·Trends 재수집 후 필요 시 standard/high 재브릿지. LLM/tev1는 분석·검증 세션 영역.
- 주의할 점: 수집 원본은 수정하지 않음(read-only). 다른 세션의 미관련 dirty(삭제·정션·수집기)는 이 커밋에 넣지 않음.

2026-11-09 [Cursor / Control Tower · multi-agent sync status protocol]
- 한 일: 「동기화해줘」기본 동작을 §A 상태 확인(fetch→tip→보드→dirty)으로 고정. Trio-Sync는 명시 요청만. `SESSION_PROMPTS` Sync Status 프롬프트 + Cursor alwaysApply 규칙 추가.
- 바꾼 파일: `AGENT_SYNC.md`, `docs/SESSION_PROMPTS.md`, `.cursor/rules/agent-sync-status.mdc`.
- 확인한 것: Desktop Junction = `C:\dev\international-analysis`. tip 우선, 대화 기억 단독으로 최신 단정 금지.
- 다음 작업: 새 Cursor/ANTIGRAVITY 세션 첫 메시지에 Sync Status 프롬프트(또는 공통 규칙 4–7) 사용.
- 주의할 점: §A에서는 무단 커밋·구현 금지.

2026-11-06 [ANTIGRAVITY / collection · 0-Byte 무다운로드 멀티모달 수집기 4종 고도화 및 34개 글로벌 싱크탱크·탐사미디어 확장]
- 한 일:
  1. [수집 세션 ➔ 전처리 세션 간 비정형·멀티모달 인터페이스 규약]에 맞춰 0-Byte 무다운로드 원칙으로 4대 핵심 수집기 멀티모달 메타데이터 추출 확장:
     - `scripts/collection/fetch_telegram_public.py`: 메시지 래퍼(`.tgme_widget_message_wrap`) 파싱으로 전환하여 `Photo_URL`(`a.tgme_widget_message_photo_wrap` 배경 URL), `Video_URL`(`video` src 및 `i.tgme_widget_message_video_thumb`), `Has_Media` 추출. 전황 지도·현장 사진 단독 게시물(텍스트 10자 미만)도 유실 없이 수집 및 맥락 태그 보강(50건 중 멀티모달 18건 포착).
     - `scripts/collection/fetch_bluesky_public.py`: `post.embed` 및 `record.embed`에서 `media_urls`(`embed.images[].thumb`/`fullsize`), `alt_texts`(`embed.images[].alt` 대체 텍스트), `has_video`(`app.bsky.embed.video`) 추출(고유 50건 중 이미지/비디오 9건, 외부 링크카드 34건 포착).
     - `scripts/collection/fetch_signal_gap_rss.py` & `scripts/collection/gov_announcements_collector.py`: `<media:content>`, `<media:thumbnail>`, `<enclosure>`, 본문 내 `<img>`/`<video>` 및 `.pdf` 원문 링크를 텍스트 절단(`[:500]`) 전에 우선 추출하여 보존하고, 아바타·로고·1x1 트래킹 픽셀·이모지 아이콘은 수집 단계에서 즉시 배제(신호 괴리 RSS 334건 중 멀티모달 137건 포착).
  2. 권위주의/감시국가(러시아·중국·이란) 독립 탐사 미디어, 남미·멕시코, 일본 및 10대 글로벌 싱크탱크(ISW, CSIS, ASPI, 카네기 유라시아, 윌슨센터, WOLA, 미주대화기구, 도쿄재단, PIIE, RUSI) 등 총 34개 피드 연동 완결 (`config/source_registry/expert_feeds.yaml`, `local_media_feeds.yaml`).
  3. 전처리 브릿지(`bridge_preprocess_lanes.py`) 연동 검증 완료:
     - `standard` 모드: 752건 원시 입력 -> 346개 클러스터, **멀티모달 포함 클러스터 35건 ➔ 120건(첨부 162개: `image` 108, `external_card` 25, `document_pdf` 24, `video` 5)으로 3.4배 증가**, 5대 해협 전원 감지(호르무즈 12, 바브엘만데브 7, 말라카 2, 보스포루스 4, 파나마 3, 대만해협 4).
     - `high` 고순도 모드: 752건 원시 입력 -> 44개 핵심 클러스터, **멀티모달 포함 클러스터 9건 ➔ 23건(첨부 37개)으로 2.5배 증가**.
  4. Trio-Sync(MD 문서 + Notion + GitHub) 실행.
- 바꾼 파일: `scripts/collection/fetch_telegram_public.py`, `scripts/collection/fetch_bluesky_public.py`, `scripts/collection/fetch_signal_gap_rss.py`, `scripts/collection/gov_announcements_collector.py`, `config/source_registry/expert_feeds.yaml`, `config/source_registry/local_media_feeds.yaml`, `data/signal_gap/*`, `data/bluesky_public/*`, `data/gov_announcements/*`, `data/automation/*`, `AGENT_SYNC.md`.
- 다음 작업: S20 울트라 엣지 노드 `git pull` 후 0-Byte 멀티모달 8대 수집 체제 무중단 가동 및 LLM/검증 세션의 멀티모달 메타데이터 소비 연동.

2026-11-06 [ANTIGRAVITY / preprocessing · 1단계 무다운로드 멀티모달(이미지·영상·문서) 전처리 구축 및 수집 가이드라인 확립]
- 한 일:
  1. `scripts/automation/preprocess_signals.py`에 1단계 무다운로드 멀티모달 메타데이터 정형화(`extract_multimodal_metadata`) 및 시각 노이즈 필터링 구현:
     - 원본 이미지·영상 바이너리를 다운로드하지 않고 HTML(`<img>`, `<video>`, `<iframe>`), 인라인 미디어 링크, 수집기 명시 필드(`pdf_url`, `external_link`, `external_title`, `media_urls`, `alt_texts`)에서 첨부 메타데이터(`media_attachments`)와 대체 텍스트(`visual_alt_texts`) 추출.
     - 대체 텍스트(`alt_text`)를 본문 엔티티 태깅 및 클러스터링 토큰화에 합류시켜 사진/외부카드 설명 속 해협·공급망 키워드 복원.
     - 시각 노이즈 URL(`is_visual_noise_url`: 아바타, 아이콘, 로고, 1x1 트래킹 픽셀, 배너 광고, Giphy/Tenor/9gag 밈 도메인) 및 밈/유머짤(`VISUAL_MEME_OR_CLICKBAIT_KEYWORDS`) 자동 차단.
     - 4대 시각 모달리티(`SATELLITE_IMAGERY`, `TACTICAL_MARITIME_MAP`, `FIELD_PHOTO_VIDEO`, `OFFICIAL_DOCUMENT_PDF`) 태깅 및 `visual_verification_state: "UNVERIFIED_METADATA_ONLY"` 가드레일 적용.
  2. `scripts/pipeline/bridge_preprocess_lanes.py` 멀티모달 스키마(`v1.1_multimodal`) 확장 및 최신 725건 실데이터 정제:
     - `standard` 모드: 725건 -> 339개 클러스터 (멀티모달 포함 35개 클러스터, 첨부 42건: `external_card` 21, `document_pdf` 20, `video` 1).
     - `high` 고순도 모드: 725건 -> 35개 핵심 클러스터 (멀티모달 포함 9개 클러스터, 첨부 11건, 호르무즈 7·대만해협 4·바브엘만데브 3·보스포루스 3·파나마 2).
  3. `docs/current/PREPROCESSING_SESSION_PROMPT.md`에 [수집 세션 ➔ 전처리 세션 간 비정형·멀티모달 인터페이스 규약] 명문화.
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `docs/current/PREPROCESSING_SESSION_PROMPT.md`, `data/automation/*`, `AGENT_SYNC.md`.
- 다음 작업: 데이터 수집 담당 세션에서 블루스카이(`embed.images[].alt`/`thumb`), 텔레그램(`Photo_URL`/`Video_URL`), RSS(`media:content`/`enclosure`) 메타데이터 추출 필드 확장.

2026-11-05 [Cursor / Validation·QA · Trio-Sync]
- 한 일: 외부 AI 자문(Grok/ChatGPT/Gemini/DeepSeek/Kimi/Claude) 대조 후 다자간 검증 **판정 기준**을 `VALIDATION_PLAN` §10.4로 고정. 증거 리포트 과장(75%·NIST 준수) 재완화. MD→Notion→GitHub 동기화.
- 바꾼 파일: `docs/current/VALIDATION_PLAN.md`, `docs/evidence/early_warning_backtest_report.md`, `AGENT_SYNC.md`.
- 확인한 것: 축 분리(tev1 단계·Gemma claim 근거·DeepSeek 해석), tev1은 산식 단계 미열람, Stage1 블라인드 잠금, 자동 accept 금지, T1–T8 트리거, 만장일치율 KPI 제외. `validation_backtest_log` 사람 완료 행은 여전히 0에 가깝다.
- 다음 작업: LLM 세션이 §10.4 스키마·프롬프트 격리로 호출 구현(산식 변경 금지). QA는 동결 2~3건 선등록 + Stage1 표본. DB는 완료 판정만 append-only.
- 주의할 점: 3모델 다수결≠정답. tev1 10건≠Human acceptance. `SESSION_PROMPTS.md`·수집기·산식·DB DDL·대시보드 미수정. `data/tev1_backtest_results.json` 작업 트리 변경은 본 커밋에 넣지 않음.

2026-11-05 [ANTIGRAVITY / 다자간 독립 검증단 모델 확충: DeepSeek-R1 & Gemma 2 구축]
- 한 일:
  1. 단일 심판(`tev1`) 한계 극복을 위한 검증단 모델 확충:
     - `deepseek-r1:7b` (4.7GB): CoT 기반 비판적 반박(Adversarial Critic) 및 과잉 경보/논리적 비약 방어 모델 설치 완료.
     - `gemma2:9b` (5.4GB): 구글의 엄격한 사실성(Factuality/Faithfulness) 기준 원문 왜곡 검증 모델 설치 완료.
  2. 완성된 6대 오픈소스 LLM 분업 체계 확립:
     - 분석·생성 3총사: `qwen2.5:7b` (다국어 팩트 추출) ➔ `exaone3.5:7.8b` (한국어 전략 브리핑) & `llama3.1:8b` (글로벌 영문 브리핑)
     - 독립 검증단 3심제 + 산식: `tev1:latest` (의사결정 주심) + `deepseek-r1:7b` (비판관) + `gemma2:9b` (사실성 감사관) + 결정론적 산식 (수학적 가드레일)
  3. 16GB RAM 환경 보호 원칙: 검증 단계에서도 모델별 순차 호출(`keep_alive="2s"`)을 엄수하여 메모리 점유율을 상시 5GB 안팎으로 유지.
  4. 트리오 동기화 프로토콜(MD 문서 최신화 + Notion 전체 동기화 + GitHub 원격 푸시) 실행.
- 바꾼 파일: `AGENT_SYNC.md`, Ollama 모델 레지스트리, Notion 프로젝트 허브.
- 확인한 것: Ollama에 6개 모델 정상 등록 확인, Notion 3대 영역(작업 보드, 문서 보관소, 조기경보 리포트) 동기화 완료, GitHub 원격 푸시 완료.
- 다음 작업: 5대 감시축 10건 동결 사례 대상 [다자간 백테스트 엔진(Multi-Model Backtest)] 연동 및 비교 감사 리포트 산출.
- 주의할 점: 다중 모델 구동 시 반드시 순차 호출 원칙을 지키며 동시 상주를 금지함.

2026-11-05 [ANTIGRAVITY / 블루스카이(Bluesky) 공식 수집기 신설 & 텔레그램 경량화 8대 수집기 체제 완결]
- 한 일:
  1. 블루스카이(Bluesky AT Protocol) 공식 공개 수집기 신설 (`scripts/collection/fetch_bluesky_public.py`):
     - API 키나 로그인 인증이 불필요한 공식 오픈 XRPC 엔드포인트(`https://api.bsky.app/xrpc/app.bsky.feed.searchPosts`) 연동.
     - 8대 전략 감시 쿼리(호르무즈, 바브엘만데브, 대만해협, 말라카, 파나마, 대중수출통제, OFAC제재, 핵심광물) 구성.
     - 시운전 결과: 고유 지정학/물류 포스트 33건 즉시 수집, `data/bluesky_public/` 내 JSON/CSV 및 영수증 자동 저장.
     - `signal_class: online_information_environment_signal` 및 `verification_state: UNVERIFIED` 가드레일 준수.
  2. 텔레그램 공개 웹 프리뷰 OSINT 수집기 경량화 리팩토링 (`scripts/collection/fetch_telegram_public.py`):
     - 스마트폰(Termux) 및 엣지 노드 호환을 위해 무거운 `pandas` 의존성을 제거하고 순수 `requests` + `bs4` + 표준 `csv` 구조로 전면 개편.
     - 5대 핵심 공개 채널(`@rybar`, `@UaOnlii`, `@sepah_pasdaran`, `@AlArabiya`, `@army21ye`) 총 40건 수집 및 영수증 발행 완료.
  3. 전체 파이프라인 및 엣지 오케스트레이션 확장:
     - 갤럭시 S20 울트라 엣지 러너(`scripts/collection/run_phone_collector.py`): 기존 6종에서 블루스카이·텔레그램이 추가된 8종 경량 수집기 체제로 확장.
     - Airflow DAG(`dags/early_warning_pipeline_dag.py`): 13개 병렬 수집기 체제(`collect_bluesky`, `collect_telegram`, `collect_federal_register` 포함)로 정렬.
     - 통합 파이프라인(`scripts/run_pipeline.py`) 및 소스 레지스트리(`config/source_registry/opinion_sources.yaml`) 연동 완료.
- 바꾼 파일: `scripts/collection/fetch_bluesky_public.py`, `scripts/collection/fetch_telegram_public.py`, `scripts/collection/run_phone_collector.py`, `dags/early_warning_pipeline_dag.py`, `scripts/run_pipeline.py`, `config/source_registry/opinion_sources.yaml`, `AGENT_SYNC.md`.
- 확인한 것: 블루스카이 33건, 텔레그램 40건 정상 수집 및 영수증 확인, DAG 및 전체 파이프라인 py_compile 통과.
- 다음 작업: S20 울트라 실기기에서 `git pull` 후 8종 수집기 자동 실행 및 Git 푸시 확인.
- 주의할 점: SNS 데이터는 국민 여론이나 단독 Alert Level 격상용으로 사용하지 않고 정보환경 신호로만 기록.

2026-11-05 [ANTIGRAVITY / preprocessing · 고순도 모드(High-Purity Mode) 파이프라인 구축 및 검증]
- 한 일:
  1. `scripts/automation/preprocess_signals.py`에 `--purity-mode high` (고순도 전처리 엔진) 구현:
     - 1차: 노이즈/광고/외교의전 외에 `RETROSPECTIVE_OR_NON_CURRENT_KEYWORDS`(과거 회고, 자서전 도서 출간, 가정법 잡담, 부고 등) 정밀 배제 필터 구축.
     - 2차: 하드 엔티티 관문(Hard-Entity Gate) 적용 - 5대 해협, 한국 6대 공급망 품목, 또는 지정학 핵심 핫스팟+위기 이벤트가 명시된 신호만 통과시켜 일반 정치 단신 전면 차단.
     - 3차: 교차검증 신뢰도 계층화(Tier-1: 복수 출처 확인, Tier-2: 고신뢰 권위 기관 단독) 및 단일 저신뢰 출처 자동 배제.
  2. `scripts/pipeline/bridge_preprocess_lanes.py`에 `--purity-mode standard|high` CLI 인자 및 고순도 산출물 분리 저장 지원:
     - 블루스카이(33건)·경량 텔레그램(40건) 포함 4대 레인 총 451건 연동 실증: Standard 242개 클러스터(68건 배제), High-Purity 29개 초고순도 클러스터(Tier-1 9건, Tier-2 20건, 343건 배제) 생성.
     - 5대 해협(호르무즈 5건, 바브엘만데브 3건, 대만해협 4건, 파나마 2건, 보스포루스 1건) 및 핵심 공급망(반도체 12건, 원유 11건, LNG 1건) 신호 정밀 포착.
  3. 다운스트림 연계 및 안전 원칙:
     - Alert Level 임의 확정 배제 원칙 준수 (`verification_state: "UNVERIFIED"`, `alert_level_set: false`).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/canonical_signals_high_purity_latest.json`, `data/automation/preprocess_rejects_high_purity_latest.json`, `data/automation/preprocess_summary_high_purity_latest.json`, `AGENT_SYNC.md`.

2026-11-03 [ANTIGRAVITY / preprocessing · 4단계 다국어 전처리 고도화 및 4대 레인 정형화 브릿지 완결]
- 한 일:
  1. `scripts/automation/preprocess_signals.py` 4단계 파이프라인 전면 고도화:
     - Step 1: 7개 국어 + 한/중 CJK 노이즈 사전(Meduza 러시아 하키, 대만 PTT Gossiping 유흥·연예, 스폰서 UTM 등) 및 의례적 외교 수사(`DIPLOMATIC_PROTOCOL_KEYWORDS`: 축전·문화행사·엑스포 홍보 등) 분리 필터 구축. `people.com.cn`이 `people.com` 노이즈 도메인으로 오탐되던 정규식 경계 버그 수정.
     - Step 2: 7개 국어(EN, FR, PT, DE, ES, RU, AR) NFKD 악센트 제거, 아랍어(Tashkeel·Alef·Teh Marbuta) 및 키릴어(`ё→е`) 정규화, NLTK 미설치 환경에서도 동작하는 내장 7개 국어 불용어 사전(`_FALLBACK_STOPWORDS`) 및 SnowballStemmer 연동.
     - Step 3: 발행 시각 기반 72시간 시간창 가드(`_within_time_window`), 권위도·엔티티 밀도 기반 대표 헤드라인 선정, 다중 출처(`sources`, `source_types`, `observed_lanes`) 누적 군집화.
     - Step 4: 5대 해상 병목 표준코드(`CHOKEPOINT_HORMUZ`, `CHOKEPOINT_BAB_EL_MANDEB`, `CHOKEPOINT_MALACCA`, `CHOKEPOINT_BOSPHORUS`, `CHOKEPOINT_PANAMA` + `CHOKEPOINT_TAIWAN_STRAIT`) 및 한국 6대 핵심 공급망 품목(`CRUDE_OIL`, `NATURAL_GAS_LNG`, `SEMICONDUCTOR`, `RARE_EARTHS`, `BATTERY_MINERALS`, `GRAIN_FOOD`), 5대 위기 이벤트 다국어 사전 태깅.
  2. `scripts/pipeline/bridge_preprocess_lanes.py` 구현 및 스마트폰(S20 Ultra) 동기화 실데이터 검증:
     - 4대 레인 원시 레코드 378건(FAST 234, CONTEXT 60, OPINION 84, BASELINE 7) 일괄 정제 → 노이즈·비관련 49건 배제(`preprocess_rejects_latest.json`), 유효 329건을 209개 대표 클러스터(`canonical_signals_latest.json`)로 압축(다중 출처 클러스터 21개, 호르무즈 3건, 바브엘만데브 1건, 대만해협 3건, 원유 11건, LNG 1건, 반도체 14건).
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/canonical_signals_latest.json`, `data/automation/preprocess_rejects_latest.json`, `data/automation/preprocess_summary_latest.json`, `docs/current/PREPROCESSING_SESSION_PROMPT.md`, `AGENT_SYNC.md`.
- 확인한 것: `--self-test`, `bridge_preprocess_lanes.py`, `auto_anomaly_scanner.py --dry-run` 모두 무결성 통과. 모든 클러스터 `verification_state="UNVERIFIED"`, `alert_level_set=false` 원칙 준수.
- 다음 작업: 교차검증 및 LLM 3-Tier 분석 세션에서 `data/automation/canonical_signals_latest.json`을 입력으로 소비하도록 연결.
- 주의할 점: 수집기(`scripts/collection/*`), Airflow DAG, DB DDL, 대시보드 UI는 수정하지 않음. 단일 출처 신호의 임의 경보 격상 금지.

2026-11-03 [ANTIGRAVITY / 갤럭시 S20 울트라 엣지 수집 노드 실기기 가동 및 원격 Git 자동 푸시 완결]
- 한 일:
  1. 갤럭시 S20 울트라(Termux) 실기기 24/7 무중단 수집 노드 가동 및 깃허브 원격 푸시 실증 검증 완료:
     - 6대 경량 수집기(해협 병목 3.94초, 백악관 RSS 0.91초, 연방관보 REST 1.10초, 정부발표문 22.42초, 4대권역 RSS 6.68초, 로컬여론 19.18초) 단 60초 만에 6/6 전원 수집 성공.
     - GitHub Personal Access Token(PAT) 기반 자동 인증 연동 및 17개 원시 데이터 파일 원격 푸시 성공 (`0a45c12`).
     - 메인 PC에서 `git pull`을 통한 엣지 수집 데이터 무손실 흡수 검증 완료.
  2. 크롤링 법적/윤리적 안전성(Compliance) 정립:
     - 퍼블릭 도메인 정부 공식 API(Federal Register) 및 공인 RSS(백악관, 외교부)만 소비.
     - Selenium 및 무단 브라우저 스크래핑 배제, 1시간 저빈도 호출로 서비스 약관 및 저작권 침해 우려 원천 차단.
- 바꾼 파일: `AGENT_SYNC.md`, `data/phone_collector_status.json`, `data/*`.
- 확인한 것: S20 울트라 실기기 6/6 성공 영수증 확인, 원격 깃허브 커밋(`0a45c12`) 반영 및 PC 로컬 풀 정상 동기화.
- 다음 작업: 전처리 세션에서 흡수된 원시 데이터(`data/`) 기반 4단계 지능형 전처리 고도화 진행.
- 주의할 점: S20 울트라 24시간 가동 시 배터리 최적화 해제 및 termux-wake-lock 활성화 유지.

2026-11-03 [Cursor Agent / trio-sync · phone edge verified]
- 한 일: 사용자 폰 수정·푸시 후 GitHub 검증(0a45c12 등 `data(edge)` 3커밋, 6/6 SUCCESS, `data/gov_announcements/*20261103*`). Active Work Board·핸드오프 갱신 후 Trio-Sync(MD→Notion→GitHub).
- 바꾼 파일: `AGENT_SYNC.md`.
- 확인한 것: `origin/cursor/actions-light-collection` tip=`0a45c12`, 작성자 `heartyhong2002-png`, 로컬 working tree clean 후 본 동기화 커밋.
- 다음 작업: 일상 엣지 수집 유지. 추가 하드닝/Trio는 요청 시.
- 주의할 점: Alert Level·DB 스키마·LLM 스코어링 미변경. 유료 API는 기본 파이프라인 비활성 유지.

2026-11-03 [Cursor Agent / phone git-sync harden]
- 한 일: 폰 `--sync-git` 오류 대응. 커밋 시 `-c user.name/email`(전역 config 미수정), 단계별 stderr 출력, rebase 실패 시 abort, push 인증 힌트, `start_phone.sh` 명시 브랜치 pull.
- 바꾼 파일: `scripts/collection/run_phone_collector.py`, `start_phone.sh`, `AGENT_SYNC.md`.
- 확인한 것: (당시) GitHub에 `data(edge):` 없음 → 실패와 일치. **후속**: 사용자 수정·푸시 후 `0a45c12` 등 원격 반영 확인 완료.
- 다음 작업: (완료) 폰 재시도·원격 검증.
- 주의할 점: PAT/SSH는 폰에 유지. 전역 `git config`는 건드리지 않음.

2026-11-03 [Cursor Agent / trio-sync · gov path fix]
- 한 일: 정부 발표 `data/gov_announcements/` 경로 통일·폰 sync rebase 가드·문서 반영분을 Trio-Sync(MD→GitHub→Notion)로 원격 동기화.
- 바꾼 파일: `scripts/collection/gov_announcements_collector.py`, `scripts/db/build_database.py`, `scripts/collection/run_phone_collector.py`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `data/gov_announcements/*`, `AGENT_SYNC.md`.
- 확인한 것: 커밋·푸시 대상 브랜치 `cursor/actions-light-collection`.
- 다음 작업: 폰 `git pull` 후 `--once --sync-git`로 정부 발표 원격 반영 확인.
- 주의할 점: `scripts/data/`는 계속 gitignore. Alert/DB 스키마/LLM 미변경.

2026-11-03 [Cursor Agent / collection · gov path fix for phone sync]
- 한 일: 폰 `--sync-git`가 `data/`만 푸시하는데 `gov_announcements_collector`가 `scripts/data/`(gitignore)에 쓰던 누락을 수정. 산출/DB 적재 경로를 `data/gov_announcements/`로 통일. `sync_to_git`의 `pull --rebase` 실패 시 push 중단.
- 바꾼 파일: `scripts/collection/gov_announcements_collector.py`, `scripts/db/build_database.py`, `scripts/collection/run_phone_collector.py`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `AGENT_SYNC.md`, (마이그레이션) `data/gov_announcements/*`.
- 확인한 것: 레거시 `scripts/data/gov_announcements` JSON을 `data/gov_announcements/`로 복사. `scripts/data/`는 계속 gitignore.
- 다음 작업: 폰에서 `git pull` 후 1회 `--once --sync-git`로 정부 발표가 GitHub `data/gov_announcements/`에 올라오는지 확인.
- 주의할 점: DB/대시보드/LLM·Airflow `|| true`는 이번 범위 밖. issues 경로는 아직 `scripts/data/issues/`.

2026-11-03 [ANTIGRAVITY / 2-Tier 분산 파이프라인 완결 및 패킷 A Federal Register 연동]
- 한 일:
  1. 엣지-코어 2-Tier 분산 데이터 파이프라인 완성:
     - `scripts/collection/run_phone_collector.py`: 수집 사이클 종료 시 `git add data/` -> auto-rebase -> `git push`를 수행하는 `--sync-git` 옵션 구현.
     - `dags/early_warning_pipeline_dag.py`: 파이프라인 개시 직후 폰이 올린 엣지 데이터를 흡수하는 `sync_edge_collection_data` 태스크를 신설하고 수집 배리어와 연동.
     - `start_phone.sh`: `--sync-git` 가이드 추가.
  2. 패킷 A 미국 연방관보(Federal Register) 선택 수집기 신규 구현:
     - `scripts/collection/fetch_federal_register.py`: 공식 REST API(`https://www.federalregister.gov/api/v1/documents.json`) 기반 무인 수집기 구축.
     - 상무부(BIS), 재무부(OFAC), 무역대표부(USTR), 관세국경보호청(CBP) 등 핵심 규제/제재/관세 고시 타깃팅.
     - `official_raw_v1` 스키마 준수, 영수증(`data/federal_register/receipt_latest.json`) 및 CSV/JSON 자동 저장.
     - 순수 `requests` + `csv` 기반 경량화로 S20 울트라 및 PC 전 환경 100% 호환 (2초 시운전 통과).
  3. 시스템 통합:
     - `config/source_registry/government_sources.yaml`: `us_federal_register_documents_api`의 수집기를 `scripts/collection/fetch_federal_register.py`로 갱신.
     - `scripts/run_pipeline.py`: `--with-federal-register` 선택 플래그 지원 추가.
     - `scripts/collection/run_phone_collector.py`: S20 울트라 6대 경량 수집기 레인에 Federal Register 기본 편입 완료.
- 바꾼 파일: `scripts/collection/run_phone_collector.py`, `dags/early_warning_pipeline_dag.py`, `scripts/collection/fetch_federal_register.py`, `config/source_registry/government_sources.yaml`, `scripts/run_pipeline.py`, `start_phone.sh`, `AGENT_SYNC.md`.
- 확인한 것: Federal Register 10건 정상 수집 및 영수증 확인, DAG 컴파일 통과, 엣지 노드 6종 수집 레인 정렬.
- 다음 작업: S20 울트라에서 `git pull` 후 `bash start_phone.sh --sync-git` 가동 확인.
- 주의할 점: Federal Register는 공식 고시 신호이며 선거 결과 예측이나 단일 출처 Alert 격상용으로 사용하지 않음.

2026-11-03 [ANTIGRAVITY / Edge-to-Core 2-Tier 분산 파이프라인 아키텍처 확립]
- 한 일:
  1. 엣지 수집(S20 울트라)과 코어 분석(메인 PC / Airflow) 간의 지연 시간 및 파이프라인 재설계 전략 수립:
     - Tier 1 (Edge Node): 갤럭시 S20 울트라가 24/7 저전력으로 5대 수집기를 무중단 주기 실행하고, 수집 완료 즉시 원시 데이터(`data/*`)를 Git으로 자동 푸시(`--sync-git`).
     - Tier 2 (Core PC): Airflow 파이프라인 맨 앞단에 `sync_edge_data` 태스크를 신설하여 엣지 노드가 푸시한 최신 데이터를 자동 흡수(Pull)한 후 무거운 지능형 전처리(`preprocess_signals.py`)로 연결.
     - 24시간 신호 유실 제로(Zero-Loss) 및 엣지-코어 R&R 완전 분리 달성.
- 바꾼 파일: `AGENT_SYNC.md`.
- 확인한 것: Notion 동기화 및 2-Tier 분산 파이프라인 연동 착수 준비.
- 다음 작업: `run_phone_collector.py`에 `--sync-git` 옵션 구현 및 `dags/early_warning_pipeline_dag.py` 엣지 동기화 태스크 연동.
- 주의할 점: 폰의 Git 푸시는 수집 데이터(`data/`)에 한정, 충돌 방지를 위해 자동 rebase/pull 선행.

2026-11-03 [ANTIGRAVITY / 갤럭시 S20 울트라 24/7 무중단 엣지 수집 노드 구축 및 검증 완결]
- 한 일:
  1. 갤럭시 S20 울트라(Termux) 24/7 전용 무중단 자동 수집 오케스트레이터(`scripts/collection/run_phone_collector.py`) 구축:
     - 5대 경량 수집기(해협 병목, 백악관 공식 브리핑, 주요국 정부 발표문, 4대 권역 신호 괴리 RSS, 로컬 포럼 여론) 무인 순차 실행.
     - 서브프로세스 격리 및 타임아웃 보호로 단일 수집기 실패 시에도 프로세스 중단 방지(Fault-Tolerant).
     - 실행 상태 영수증(`data/phone_collector_status.json`) 자동 기록 및 시간 단위 스케줄러 내장.
  2. 안드로이드 ARM64 빌드 호환성 개선:
     - `scripts/collection/fetch_signal_gap_rss.py`에서 `pandas` 의존성을 제거하고 표준 라이브러리 `csv.DictWriter`로 전면 리팩토링.
     - 원클릭 백그라운드 구동 셸 스크립트(`start_phone.sh`) 작성 (CPU Wakelock 자동 활성화).
  3. 실기기 검증:
     - 로컬 테스트: 5개 수집기 55초 만에 5/5 전원 수집 성공 확인.
     - 갤럭시 S20 울트라(Termux) 실기기 시운전 통과 및 가동 성공.
- 바꾼 파일: `scripts/collection/run_phone_collector.py`, `start_phone.sh`, `scripts/collection/fetch_signal_gap_rss.py`, `AGENT_SYNC.md`.
- 확인한 것: S20 울트라 실기기에서 C 컴파일 라이브러리 없이 5개 수집기 정상 가동 및 상태 영수증 기록 확인.
- 다음 작업: S20 울트라 → 메인 PC/GitHub 데이터 자동 동기화(Sync) 파이프라인 구성 후 패킷 A Federal Register 선택 수집기 연동.
- 주의할 점: 엣지 수집 노드는 순수 requests/feedparser 기반 초경량화 유지, Alert Level 임의 판정 금지.

2026-11-02 [ANTIGRAVITY / 전처리 세션 분리 & 엣지 수집 노드(S20 울트라) 경량화]
- 한 일:
  1. 비정형 데이터 전처리 및 신호 필터링 전담 세션 분리: `docs/current/PREPROCESSING_SESSION_PROMPT.md` 생성 및 `docs/SESSION_PROMPTS.md` 제2-1절 공식 등록 완료.
  2. 엣지 디바이스(갤럭시 S20 울트라 / Termux) 기반 24시간 무중단 수집 노드 구축 환경 지원.
  3. `scripts/collection/fetch_maritime_chokepoints.py` 전면 경량화:
     - 안드로이드 ARM64 빌드 병목을 유발하는 무거운 C 컴파일 라이브러리(`yfinance`, `pandas`, `lxml`) 의존성 제거.
     - 순수 `requests` 기반 Yahoo Finance v8 차트 API 직통 모드 도입 (실패 시 yfinance fallback).
     - 7개 금융/에너지 프록시 지표(BDRY, ZIM, AMKBY, FRO, 브렌트유, WTI, 천연가스) 및 5대 해협 리스크 수집 시운전 통과 (2초 컷).
- 바꾼 파일: `docs/current/PREPROCESSING_SESSION_PROMPT.md`, `docs/SESSION_PROMPTS.md`, `scripts/collection/fetch_maritime_chokepoints.py`, `AGENT_SYNC.md`.
- 확인한 것: 로컬 환경에서 7개 금융/에너지 프록시 및 5대 해협 리스크 데이터 수집 및 영수증 저장 정상 완료.
- 다음 작업: S20 울트라 엣지 노드 시운전 확인 및 패킷 A Federal Register 선택 수집기 연동.
- 주의할 점: 엣지 수집 노드는 순수 requests 기반 초경량화 유지, Alert Level 임의 판정 금지.

2026-11-02 [ANTIGRAVITY / preprocessing · 4단계 지능형 전처리 파이프라인 설계 및 세션 착수]
- 한 일: `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`, `COLLECTION_PIPELINE_ARCHITECTURE.md`, `PREPROCESSING_SESSION_PROMPT.md` 분석 완료. 4단계 지능형 전처리(1. 다국어 노이즈 및 의례적 외교 수사 배제, 2. 7개 국어 정규화 및 Zero-Crash Fallback, 3. 시맨틱 군집화 및 다중 출처 추적성 강화, 4. 5대 해협 및 한국 6대 핵심 공급망 정밀 사전 매핑) 아키텍처 수립 및 개선 계획 보고 완료.
- 바꾼 파일: `AGENT_SYNC.md`, `docs/current/PREPROCESSING_SESSION_PROMPT.md`.
- 확인한 것: 전처리 세션의 R&R(수집기·Airflow·DB·대시보드 수정 금지, `verification_state: "UNVERIFIED"` 엄수) 재확인.
- 다음 작업: `scripts/automation/preprocess_signals.py` 4단계 파이프라인 전면 고도화 구현 및 단위 테스트.
- 주의할 점: 단일 출처 임의 경보 격상 금지, 16GB RAM 환경 경량화 유지.

2026-11-02 [Cursor / Control Tower · local HTML console]
- 한 일: `run_pipeline.py`를 감싸는 로컬 HTML 콘솔 프로토타입 추가. 프리셋 default/collect-only/light, `/api/run`·`/api/status`, 대시보드 링크.
- 바꾼 파일: `scripts/console/app.py`, `scripts/console/static/index.html`, `README.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md`.
- 확인한 것: stdlib `http.server`만 사용. LLM/배포/Airflow UI 비포함.
- 다음 작업: 로컬에서 `python scripts/console/app.py` 후 light 프리셋 스모크.
- 주의할 점: 127.0.0.1 전용. 공개 바인딩·인증 없음.

2026-11-02 [Cursor Agent / data-collection · X public API]
- 한 일: 공식 X API v2 `GET /2/tweets/search/recent` 선택 수집기를 추가했다. Bearer 토큰·1페이지·공개 포스트만. 기본 파이프라인에는 넣지 않았다.
- 바꾼 파일: `scripts/collection/fetch_x_public.py`, `scripts/run_pipeline.py`(`--with-x`), `config/source_registry/opinion_sources.yaml`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `AGENT_SYNC.md`.
- 확인한 것: `py_compile` 통과. 토큰 없이 실행 시 `AUTH_REQUIRED` 영수증만 저장하고 API를 호출하지 않음. 키/Authorization은 영수증에 쓰지 않음.
- 다음 작업: 사용자가 developer.x.com에서 앱·Bearer·선불 크레딧을 준비한 뒤 `X_BEARER_TOKEN`을 `.env`에 넣고 `python scripts/collection/fetch_x_public.py --max-results 10` 또는 `--with-x`로 1회 소량 시험.
- 주의할 점: X는 종량제다. 국민 여론·Alert Level로 해석하지 않는다. 비공식 스크래핑·비공개 계정 수집 금지. DB/대시보드/LLM 파일은 수정하지 않았다.

2026-11-02 [Cursor Agent / preprocess · 노이즈·비지정학 hard-drop 강화]
- 한 일:
  1. `classify_article()` 도입: keep/drop + 사유(`noise_domain` / `ad_or_soft_section` / `entertainment_sports_noise` / `low_geopolitical_relevance` 등).
  2. 연예·스포츠·광고·소프트뉴스 URL 섹션·한국어 노이즈 키워드 보강. `MIN_RELEVANCE_SCORE=0.5` 미만이고 엔티티도 없으면 drop.
  3. 정부·공식 채널만 관련도 예외(`official_source_bypass`). 통신사 전재는 예외 없음.
  4. `run_pipeline_preprocessing(..., return_rejects=True)`로 배제 사유 집계 가능. Notion Active Work Board 동기화 완료.
- 바꾼 파일: `scripts/automation/preprocess_signals.py`, `AGENT_SYNC.md`.
- 확인한 것: 샘플 10건 기준 ESPN/TMZ/광고/열애설/비관련 BI 기사 drop, BRICS·Saudi oil·White House keep. `py_compile` 통과.
- 다음 작업: 실제 수집 JSON/CSV에 대해 reject 영수증 파일(`data/.../preprocess_rejects_latest.json`) 옵션 연결, 필요 시 `nltk`/`langdetect`/`rapidfuzz` requirements 반영.
- 주의할 점: Alert Level·verification_state·LLM 산식은 이 세션 범위 밖. 키워드 사전만으로는 오탐/미탐 남음 — reject 로그로 검수할 것.

2026-11-02 [ANTIGRAVITY / 패킷 C 소스 레지스트리 확장 및 검증 완결]
- 한 일:
  1. 패킷 C 레지스트리 스키마(`SCHEMA.md` v2) 확립: 제재/수출통제(`regulation_notice`, `sanctions_dataset`) 및 경쟁·대립축(`relationship_role: competitor_adversary_axis`) 규격 정의.
  2. `config/source_registry/` YAML 5종 전체 정합성 정렬 (총 54개 고유 소스 식별자):
     - `government_sources.yaml`: OFAC 제재 API/HTML, BIS 수출통제 API/HTML, OpenSanctions, 중국 외교부/상무부/인민일보, 러시아 외무부/TASS, 이란 IRNA/Tehran Times 등록. (네트워크 차단/리셋 소스 `enabled: false` 격리)
     - `local_media_feeds.yaml`: 신호 괴리 분석용 독립·망명 언론(Meduza, Raseef22, China Digital Times) 등록.
     - `expert_feeds.yaml`, `opinion_sources.yaml`, `customs_sources.yaml`: 패킷 B/C/legacy 및 `relationship_role` 태깅 전수 동기화.
  3. `scripts/collection/fetch_signal_gap_rss.py` 패킷 C 계약 연동: RSS 수집 메타데이터에 `source_id`, `relationship_role`, `packet`, `content_hash` 보존 및 수집 영수증(`data/signal_gap/receipt_latest.json`) 자동 발행 연동.
  4. 실제 수집 및 스키마 검증: YAML 5종 스키마 100% 통과, 4대 권역 60건 기사 정상 수집 및 영수증 발행 확인.
- 바꾼 파일: `config/source_registry/SCHEMA.md`, `config/source_registry/government_sources.yaml`, `config/source_registry/local_media_feeds.yaml`, `config/source_registry/expert_feeds.yaml`, `config/source_registry/opinion_sources.yaml`, `config/source_registry/customs_sources.yaml`, `scripts/collection/fetch_signal_gap_rss.py`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `AGENT_SYNC.md`.
- 확인한 것: 총 54개 출처 무결성 검증 통과(Packet C 19개, A 8개, B 14개, legacy 13개). 실시간 RSS 60건 및 영수증(`receipt_latest.json`) 생성 확인.
- 다음 작업: 사용자 확인 후 Trio-Sync(MD + Notion + GitHub) 커밋·동기화 또는 다음 우선순위 진행.
- 주의할 점: 단일 관영 채널을 절대 Ground Truth로 확정하지 않고, 독립·망명 언론과의 신호 괴리(Signal Gap) 관측 센서로 유지할 것.

2026-11-02 [ANTIGRAVITY / 전체 파이프라인 시운전 및 tev1 10/10 백테스트 완결]
- 한 일:
  1. 전체 조기경보 시스템 시운전(Trial Run) 수행: 무인 이상 징후 스캐너(`auto_anomaly_scanner.py`), 4단계 다국어 전처리(`preprocess_signals.py`), 인터랙티브 관제 대시보드 생성(`generate_dashboard_v2.py`), 10대 동결 사례 백테스트(`backtest_tev1.py`).
  2. 대시보드 결측치 안전 가드레일 보강: 신호 괴리 분석 결과에서 특정 권역 자료 부족 시 `discrepancy_score: None`으로 인한 `TypeError` 예외를 방어하고, 3-Tier 한/영 브리핑 및 상태 배지("신호 대기 / 확인 필요")가 대시보드에 정상 렌더링되도록 수정.
  3. `tev1:latest` 백테스트 10/10 완결: 16GB RAM 환경에서 Ollama 버퍼 고갈(ggml failed to allocate buffer 4.47GB) 문제를 `num_ctx: 2048` 및 `keep_alive: 30s` 설정으로 완전 해결. 10건 모두 정상 응답(일치 5건, 사람 검수 유도 불일치 감사 5건 기록).
- 바꾼 파일: `scripts/dashboard/generate_dashboard_v2.py`, `scripts/validation/backtest_tev1.py`, `data/tev1_backtest_results.json`, `AGENT_SYNC.md`.
- 확인한 것: `dashboard_latest.html` 정상 렌더링(21개 이슈, 462건 정부발표), `anomalies_latest.json` 6개 핫스팟 발굴, `tev1` 10건 100% 호출 성공.
- 다음 작업: 패킷 C 소스 레지스트리 작업 또는 실시간 센서 파이프라인 정기 스케줄링.
- 주의할 점: `tev1` 단독 판단에 의존하지 않고 결정론적 산식과의 불일치를 사람 검수 트리거로 유지할 것.

2026-11-02 [ANTIGRAVITY / LLM 역할 분리(번역·분석 vs tev1 검증) 및 전처리 필수화 확립]
- 한 일:
  1. 모델 역할 경계 명확화: 번역·분석 모델(`qwen2.5` 다국어 팩트 추출 ➔ `exaone3.5` 한국어 브리핑 & `llama3.1` 글로벌 영문 브리핑)과 독립 검증 모델(**`tev1:latest`**)의 역할을 엄격히 분리하여 자기 평가 편향(Self-Evaluation Bias)을 배제함.
  2. 검증 아키텍처 재확인: 검증은 오직 `tev1`과 결정론적 `Risk Signal Score` 산식 간의 불일치(Discrepancy Audit) 및 사람 검수(Human-in-the-Loop) 강제 트리거로만 수행함을 명문화.
  3. 전처리(`preprocess_signals.py`) 필수 관문 확립: 연예·스포츠 노이즈 필터링, 중복 기사 압축, 5대 해협(호르무즈·홍해·말라카·흑해·파나마) 및 핵심 공급망 엔티티 정규화가 LLM 환각 방지와 `tev1` 검증 신뢰도의 필수 전제 조건임을 확립.
  4. 트리오 동기화 프로토콜(MD 문서 + Notion + GitHub)에 따라 노션 프로젝트 허브 및 깃 저장소 일괄 동기화 실행.
- 바꾼 파일: `AGENT_SYNC.md`, Notion 프로젝트 허브(작업 보드, 문서 보관소, 조기경보 리포트), GitHub 원격 저장소.
- 확인한 것: Notion 허브 및 보드 DB 정상 갱신 완료, `cursor/actions-light-collection` 브랜치 정상 푸시 확인.
- 다음 작업: 5대 감시축 tev1 10건 백테스트 정량 리포트(`docs/evidence/`) 공식 문서 갱신 및 사람 검수 대기열 연동.
- 주의할 점: 16GB 메모리 보호를 위해 tev1 호출 시에도 순차 호출 원칙을 엄수할 것.

2026-11-02 [ANTIGRAVITY / LLM 3-Tier Canonical Pivot 파이프라인 전환]
- 한 일: 갤럭시 북5 프로(16GB RAM) 환경에 맞춰 불필요·대형 모델 4종(`mistral-nemo`, `yandex-gpt-5-lite:8b`, `falcon3:7b`, `llama3-elyza-jp-8b`)을 삭제(22.3GB 확보)하고 `llama3.1:8b`를 신규 설치하여 3단계 순차 아키텍처(Stage 1 `qwen2.5:7b` 다국어 분석 및 표준 영문 JSON 추출 → Stage 2-A `exaone3.5:7.8b` 한국어 공급망·외교 브리핑 생성 & Stage 2-B `llama3.1:8b` 글로벌 영문 브리핑 정제)로 개편.
- 바꾼 파일: `scripts/analysis/analyze_signal_gap.py`, `scripts/analysis/analyze_middle_east_osint.py`, `scripts/analysis/analyze_ib_insights.py`, `scripts/validation/verify_model_consensus.py`, `data/signal_gap/signal_gap_analysis.json`, `AGENT_SYNC.md`.
- 확인한 것: 단계별 일괄 호출 및 `keep_alive="2s"` 즉시 언로드로 16GB RAM에서 단일 모델(약 4.8GB)만 상주하며 스왑 없이 구동 확인. Russia(경보, 69.7점) 및 Middle_East(경보, 69.7점)에서 키릴 문자·아랍어 인용구 추출 및 한/영 양국어 대시보드·보고서 브리핑 정상 생성.
- 다음 작업: 대시보드(`generate_dashboard_v2.py` / `streamlit_dashboard.py`) 및 노션 리포트 발행기에서 신규 생성된 `korean_headline`/`korean_briefing`, `english_headline`/`english_executive_summary` 필드를 직접 활용하도록 연동 확장.
- 주의할 점: 16GB 통합 메모리 보호를 위해 3개 모델을 동시에 메모리에 상주시키지 않고 반드시 Stage 단위로 순차 호출(`num_ctx: 4096`)할 것. `tev1:latest`는 백테스트 감사용으로 보존.

2026-10-31 [Cursor / Control Tower · cloud light collection]
- 한 일: 매일 실패하던 Actions 워크플로를 `scripts/collection/*` 경로·Python 3.13 가벼운 RSS 레인으로 재작성. DATA_COLLECTION_GUIDE §8.5 문서화.
- 바꾼 파일: `.github/workflows/daily_pipeline.yml`, `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md`.
- 확인한 것: 이전 실패 원인 = `scripts/fetch_kaggle_datasets.py` 등 옛 경로. 스케줄은 gov/WH/signal-gap/financial만; Kaggle은 dispatch+secrets.
- 다음 작업: `workflow_dispatch` 1회 검증. 무거운 수집·LLM은 로컬 유지.
- 주의할 점: Actions 산출물은 스냅샷일 뿐 Alert/`verification_state` 아님. GDELT Cloud 기본 호출 금지.

2026-10-30 [Cursor / Control Tower · 트리오 동기화]
- 한 일: Active Work Board에 6축·Python 3.13·trio-sync를 `done`으로 마감. Notion 허브(6대 이슈 감시축)·이력 Phase 5·보드 `trio-sync-20261030` 반영 후 로컬 `notion_manager.py --all` 실행. GitHub는 PR #5 브랜치에 푸시.
- 바꾼 파일: `AGENT_SYNC.md`. Notion: hub / history / Active Work Board.
- 확인한 것: 허브 표·우선순위·콜아웃이 MD SoT와 정합. `.venv` Python 3.13.15.
- 다음 작업: PR #5 머지. 세션 2는 패킷 A+B Federal Register 선택 수집기.
- 주의할 점: Notion은 미러. “미국 정치 예측” 표현 금지. 센서 5축 ≠ 이슈 6축.

2026-10-30 [Cursor / Control Tower · cloud migrate reconcile]
- 한 일: 로컬 Git 미이전으로 `origin/main`에서 재개. 원격 `cursor/local-sync-20261028`는 main과 동일 커밋임을 확인. 대화에서만 있던 Python 3.13 표준화·세션 프롬프트 최적화를 브랜치 `cursor/python313-session-prompts-01e9`에 복원.
- 바꾼 파일: `.python-version`, `requirements.txt`, `docs/SESSION_PROMPTS.md`, `PROJECT_CONTEXT.md`, `README.md`, `AGENT_SYNC.md` (+ 로컬 `.venv`는 gitignore).
- 확인한 것: uv로 CPython 3.13.18 venv, requirements 설치, reportlab 5.1 import OK. 6대 이슈 감시축·패킷 A/B 문서는 이미 main에 있음.
- 다음 작업: 세션 2 패킷 A 수집기, DB/LLM 계약, 문서 커밋·PR.
- 주의할 점: `.venv` 커밋 금지. Windows는 3.13.15, cloud는 3.13.18 — 둘 다 3.13 계열.

2026-10-29 [Cursor / LLM 분석·경보 산식 · trio-sync]
- 한 일: tev1 10건 보조 백테스트·fixture verify·표본 self-test 실행. 노션 보고서 페이지에 1차 결과 게시. 기준 없는 성능 해석·t-test/ANOVA 조기 도입은 보류하기로 함.
- 바꾼 파일: `data/tev1_backtest_results.json`, `AGENT_SYNC.md`. 노션: `[검증] 2026-10-29 LLM·tev1 1차 테스트 결과`.
- 확인한 것: 호출 10/10 성공, 산식 일치 5·불일치 5(검수 후보). TEST fixture leak 0. OpenRouter 미호출.
- 다음 작업: VALIDATION_PLAN에 1차 합격 체크리스트(동결·URL·인용·자동승격 금지) 명문화 후 재검증. 불일치 5건을 QA 표본에 포함.
- 주의할 점: 시운전 ≠ 공식 성능. tev1 단독 Alert Level 확정 금지. p-value로 경보를 정당화하지 않음.

2026-10-29 [Cursor / Control Tower · 감시축 확장]
- 한 일: 미국 국내 정치를 **예측이 아닌 정책 리스크 조기경보**로 추가. 동맹(패킷 B)과 경쟁·대립축(패킷 C)을 함께 범위에 넣고, **패킷 A+B 동시 착수**로 확정. `PROJECT_PLAN` 6대 이슈 감시축, `DATA_COLLECTION_GUIDE` §6 반영.
- 바꾼 파일: `docs/current/PROJECT_PLAN.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md`.
- 확인한 것: 대선 승패·전쟁 발발 예측은 비범위. 센서 5축(Maritime 등)과 이슈 6축은 별개.
- 다음 작업: 세션 2가 registry·Federal Register/Congress/USTR·동맹 RSS를 구현. 세션 5는 이슈 축 균형 UI를 공식 데이터 이후 조정.
- 주의할 점: Notion/README에 “미국 정치 예측”으로 쓰지 말 것.

2026-10-28 [Cursor / DB-evidence 세션 시작]
- 한 일: `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`, `DATABASE_SETUP.md`, `VALIDATION_PLAN.md` 정독. `docs/current/DATABASE_VALIDATION_SESSION_PROMPT.md`는 저장소에 없음(`SESSION_PROMPTS.md` §4 + 세션 지시문으로 대체).
- 확인한 것: fixture `TEST-FIXTURE-20261010-00000001` 존재. 운영 행도 있음(`RS-20261027143228-3f787bb6` / `RSS_RUSSIA` CRITICAL held_for_review). 코드 충돌 없음(ANTIGRAVITY 소유 LLM/Streamlit 파일은 비접촉).
- 다음 작업: 트랜잭션 evidence writer, validation audit 적재, fixture 관리, 공식 뷰 4개 검증.
- 주의할 점: `REPLACE INTO` 금지, append-only 유지, TEST fixture를 운영 성과로 보고하지 않음, `.env` 비밀값 비출력.

2026-10-28 [Cursor / DB-evidence handoff]
- 한 일:
  1. `scripts/db/evidence_writer.py` — 점수/갭/경보/근거/검증을 한 트랜잭션으로 저장. `run_key` 중복 거부, 실패 롤백, 입력 어휘 검증, 완료 후 공식 뷰 조회.
  2. `scripts/db/load_validation_audit.py` — `validation_backtest_log.csv`·`review_log.csv`·오류 로그를 `alert_validation_audit`에 append. 원본 CSV 비수정.
  3. `scripts/db/manage_test_fixtures.py` — fixture ensure/verify/cleanup(views). cleanup은 dry-run 기본, `--execute` + `data_quality_audit` 후 삭제.
  4. 공식 뷰 4개에서 `TEST_*` / `test-fixture-v1` / `TEST-FIXTURE%` / `fixture_review` 운영 집계 제외.
- 바꾼 파일: `scripts/db/evidence_writer.py`, `scripts/db/load_validation_audit.py`, `scripts/db/manage_test_fixtures.py`, `scripts/db/create_views.sql`, `docs/current/DATABASE_SETUP.md`, `AGENT_SYNC.md`.
- 확인한 것: writer 스모크(삽입·중복거부·뷰 제외·정리) 통과. `manage_test_fixtures.py verify` OK. 공식 뷰 counts — current_alerts=1, evidence_trace=6, gap_trend=1, validation_summary=5. 대시보드 운영 행=`RSS_RUSSIA` CRITICAL. fixture는 베이스 테이블에만 잔존, 성과 뷰 0건. review 1건 audit 적재. `.env` 비밀값 비출력/비커밋.
- 다음 작업: LLM/scoring 세션이 `evidence_writer.save_scoring_run`을 호출하도록 연결. `validation_backtest_log.csv` 사례 행 채운 뒤 `--sources backtest` 재적재. 품질 정리 스크립트는 dry-run·`data_quality_audit` 뒤에만 실삭제.
- 주의할 점: `prototype_all_in_one.py`·대시보드·`review_log.csv` 덮어쓰기·수집기·`REPLACE INTO` 금지. TEST fixture를 운영 precision으로 보고하지 말 것. mediacloud 등 타 세션 변경 파일은 이번 커밋에 섞지 말 것.

2026-10-04 [Codex / 데이터 수집 범위 확장 결정]
- 한 일: 대시보드·교차검증 업무와 분리하여 데이터 수집·파이프라인 세션의 다음 확장 범위를 정리함.
- 바꾼 파일: `AGENT_SYNC.md`, `project-handoff.md`, `docs/current/DATA_COLLECTION_GUIDE.md`.
- 결정 사항: 항공 물류·ADS-B/공항 운항 센서, 파나마 운하 병목 센서, 다국가 세관 데이터, X 공개 정보환경 신호, 정부 홈페이지의 API/RSS/Sitemap/HTML/PDF 단계형 수집을 우선 검토함.
- 다음 작업: 신규 수집기를 만들기 전에 국가·서비스별 접근 방식과 라이선스·robots·요청 제한을 source registry로 정의하고, 원시 데이터·수집 영수증만 구현할 것.
- 주의할 점: 파나마 운하는 남미 인접 미주 병목으로 기록하며 수에즈 운하와 혼동하지 않는다. X·정부 웹 데이터는 국민 여론이나 확정 사실로 해석하지 않는다.

2026-10-10 [Codex / GDELT 대체·보조 수집기 프로토타입]
- 한 일: 원본 GDELT 2.0 DOC, Media Cloud, ACLED, Event Registry용 제한 수집기를 추가함.
- 바꾼 파일: 당시 루트에 추가한 GDELT/MediaCloud/ACLED/Event Registry 수집기 4개(현재 `scripts/collection/`으로 이동), `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md`.
- 확인한 것: Python 컴파일을 통과시켰고, 인증·429·요금 제한 시 파이프라인을 중단하지 않는 `receipt` 구조를 적용함. 현재 환경의 GDELT DOC 직접 호출은 429로 제한됨.
- 다음 작업: GDELT 호출 간격·캐시 정책을 조정하고, Media Cloud·ACLED 계정 승인 후 실제 응답 스키마를 고정해 `run_pipeline.py`에 선택 플래그로 연결할 것.
- 주의할 점: Event Registry는 보조 수단으로만 사용하며 학술 접근 승인 전에는 `AUTH_REQUIRED` 상태를 유지한다. 새 서비스 결과는 검증 세션에서 교차검증하기 전 사실이나 경보로 해석하지 않는다.

2026-10-10 [Codex / 외부 수집기 인증 재시험]
- 한 일: `.env` 인증정보를 사용해 ACLED와 Event Registry 소량 수집을 재시험함.
- 확인한 것: ACLED 예멘 3건 `HTTP 200`, Event Registry Red Sea shipping 3건 `HTTP 200`, 두 결과 모두 `complete=true`로 저장됨. Media Cloud는 기본 호스트 DNS 오류, GDELT 2.0 DOC는 `HTTP 429`로 남아 있음.
- 바꾼 파일: `docs/current/DATA_COLLECTION_GUIDE.md`, `AGENT_SYNC.md`; ACLED `.env` 덮어읽기와 Media Cloud 오류 키 마스킹을 보완함.
- 다음 작업: Media Cloud 공식 최신 API 호스트를 확인하고, GDELT 호출 간격·캐시 정책을 조정한 뒤 선택적 파이프라인 단계로 연결한다.
- 주의할 점: ACLED·Event Registry 결과는 원시 수집 데이터이며 검증 세션에서 교차검증하기 전 경보나 확정 사실로 사용하지 않는다.

2026-10-10 [Codex / Python 스크립트 인벤토리]
- 한 일: `scripts/` 하위 Python 57개를 역할별로 분류하고 `run_pipeline.py` 호출 경로를 확인함.
- 바꾼 파일: `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`.
- 확인한 것: 전체 57개 Python 파일 컴파일 통과. 활성 수집기는 `scripts/collection/`, 분석·검증·DB·대시보드는 이미 하위 폴더에 분리되어 있고 신규 외부 API 4개만 루트에 남아 있음.
- 다음 작업: 파일 이동 전에 신규 외부 API 수집기와 manual/prototype 파일의 상태를 확정하고, 영역별로 작은 이동 단위를 만든다.
- 주의할 점: `run_pipeline.py`의 경로를 먼저 갱신하지 않고 파일을 이동하지 않는다. 대시보드·교차검증 담당 세션 파일은 임의로 이동하거나 수정하지 않는다.

2026-10-04 [Codex / dashboard 세션 인수인계]
- 한 일: Figma에서 5대 감시축 중심의 `Balanced Watchboard` 시안을 만들고, 비상상황의 긴장감을 높이는 상단 위험 배너와 경보 상태 표시를 추가함.
- 바꾼 파일: `docs/current/DASHBOARD_SESSION_PROMPT.md`, `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`.
- 확인한 것: Figma 파일 `https://www.figma.com/design/pTJxYxSF0Fv6PuEicHVAhI`, 주요 프레임 `1:2`; `scripts/dashboard/generate_dashboard_v2.py`와 `scripts/dashboard/streamlit_dashboard.py`는 기존 대시보드 담당 세션 소유 파일이므로 직접 수정하지 않음.
- 다음 작업: 대시보드 세션에서 Figma 시안의 5대 축 균형, 비상 배너, 검증 상태·데이터 공백 표시를 실제 HTML/Streamlit 화면에 반영할 것.
- 주의할 점: 비상 색상은 시각적 우선순위 표현일 뿐 확정 사실을 의미하지 않는다. 단일 출처로 Alert Level을 상향하지 말고 `verification_state`와 `complete=false`를 유지한다.

2026-10-02 [Codex / session-sync 및 교차검증 상태 점검]
- 한 일: `PROJECT_CONTEXT.md`와 `AGENT_SYNC.md`를 읽고, 최신 조기경보 방향과 4대 해협 센서·GDELT 사건·복수 계통 교차검증 상태를 확인함.
- 바꾼 파일: `AGENT_SYNC.md`에 조율 전용 작업 행과 본 메모를 추가함.
- 확인한 것: `git status --short`에서 해협 수집기·교차검증기·GDELT·로컬 여론·대시보드·보고서 관련 변경이 다른 세션 작업으로 존재함. 해당 파일들은 수정하지 않음.
- 다음 작업: 교차검증 산출물의 대시보드 연결이나 추가 센서 작업은 기존 담당 세션의 변경이 커밋·정리된 뒤 파일 소유권을 다시 확인하고 진행할 것.
- 주의할 점: 단일 GDELT·Telegram·AIS·시장 신호로 Alert Level을 올리지 않는다. `verification_state`와 `complete=false` 부분 수집 상태를 유지한다.

2026-10-02 [Codex / GDELT Cloud Events 프로브]
- 한 일: GDELT Cloud v2 Events API의 인증·응답 계약을 확인하고, 페이지 수·커서·완료 여부를 기록하는 제한 수집기를 추가함.
- 바꾼 파일: `scripts/fetch_gdelt_cloud_events.py`, `data/gdelt_cloud/*`, `AGENT_SYNC.md`.
- 확인한 것: `GDELT_CLOUD_API_KEY`가 `gdelt_sk_` 형식으로 설정됨. 1행·1페이지 요청이 HTTP 200으로 성공했고, `success=true`, `data[]`, `pagination`, `meta`를 확인함. 첫 실행의 Windows cp949 출력 문제를 수정하고 재실행함.
- 다음 작업: 이벤트 응답을 AIS·항만·운임 신호와 결합하기 전, 국가·해협·공급망 이슈별 쿼리와 `verification_state` 파생 규칙을 별도로 정의할 것.
- 주의할 점: `complete=false`는 1페이지 예산에서 다음 커서가 남았다는 뜻이다. 전체 데이터로 해석하지 말고, API 쿼리 비용과 부분 커버리지를 영수증과 함께 보존한다. 기존 세션이 수정 중인 `scripts/run_pipeline.py`에는 아직 연결하지 않음.

2026-10-02 [Codex / GDELT Cloud 문서·세션 프롬프트]
- 한 일: GDELT Cloud Events를 조기경보의 보조 사건 탐지 센서로 정의하고, 부분 수집·원시/영수증 보존·교차검증·API 키 비노출 원칙을 문서화함.
- 바꾼 파일: `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/DATA_COLLECTION_SESSION_PROMPT.md`, `AGENT_SYNC.md`.
- 확인한 것: 기존 GDELT 수집기와 파이프라인은 수정하지 않았고, 기존 `scripts/run_pipeline.py` 변경과 분리된 문서 작업임.
- 다음 작업: 국가·해협·공급망 이슈별 GDELT 쿼리 템플릿과 `verification_state` 파생 규칙을 설계한 뒤 파이프라인 연결 여부를 검토할 것.
- 주의할 점: `data/gdelt_cloud/`의 `complete=false` 결과는 전체 데이터가 아니다. GDELT 사건 하나만으로 경보 단계를 올리지 않는다.

2026-10-02 [Codex / GDELT Cloud 공급망 프로토타입]
- 한 일: 홍해·후티·해상운송 검색을 대상으로 GDELT Cloud Events를 7일·10행·1페이지 범위에서 수집하고, 사건·행위자·장소·출처·검증 대기 상태를 정규화함.
- 바꾼 파일: `scripts/prototype_gdelt_supply_chain_watch.py`, `data/gdelt_cloud/supply_chain_watch_latest.json`, `AGENT_SYNC.md`.
- 확인한 것: Python 컴파일 및 API 실행 성공. 10개 후보가 저장됐고 `complete=false`로 부분 커버리지가 명시됨. Alert Level은 계산하지 않음.
- 다음 작업: AIS·항만 공지·선사 발표·운임/보험료 데이터와 시간창을 맞춰 후보 사건의 교차검증 상태를 산출할 것.
- 주의할 점: 현재 결과는 GDELT 사건 후보일 뿐 실제 공격·운항 중단·피해를 확인한 결과가 아니다. 기존 `scripts/run_pipeline.py`에는 연결하지 않음.

## Recent Handoff

2026-10-31 [Cursor / dashboard-report · 현황 종합 보고서 + Notion]
- 한 일: 10/28~10/30 세션 상태를 종합한 현황 보고서 작성 후 Notion `보고서` 허브에 발행.
- 바꾼 파일: `reports/PROJECT_STATUS_BRIEF_20261031.md`, `AGENT_SYNC.md`.
- Notion: https://app.notion.com/p/409de224b44181558398d735b78c2cb6 — `📋 [현황 종합] 2026-10-31 조기경보 시스템 상태 보고서`
- 확인한 것: 6대 이슈 축·5대 센서 UI 구분, 대시보드 표현 교정·DB 운영 행·패킷 A/B·Python 3.13·열린 다음 작업을 한 문서로 정리. 예측/발생 확정 표현 없음.
- 다음 작업: evidence_trace 경보 카드 연결, Federal Register 수집기, Streamlit은 소유권 확인 후.
- 주의할 점: 본 보고서는 Alert 신규 발령이 아님. `git add .` 금지.

2026-10-29 [Cursor Agent / collection · packets A+B registry]
- 한 일: 패킷 A/B **registry 보강** (수집기 코드는 아직 PENDING). `SCHEMA.md`에 `relationship_role`·`issue_tags`·`packet`·`shared_schema` 추가. `government_sources.yaml` v2: A=Federal Register API/RSS·Congress API·USTR RSS·Commerce/Treasury HTML(선택), B=KR/US/JP/AU/CA/UK/DE+NATO/EEAS에 `relationship_role: ally`·license/robots/fallback/required. 공통 스키마 `official_raw_v1`·White House dedupe 계약 유지.
- 바꾼 파일: `config/source_registry/SCHEMA.md`, `config/source_registry/government_sources.yaml`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `AGENT_SYNC.md`.
- 확인한 것: YAML 로드 20건(A7/B10/legacy3). 프로브 HTTP 200 — Federal Register JSON/RSS, USTR rss.xml, Treasury press HTML, NATO news, EEAS press page, Congress API landing. 403/실패 — JP MOFA·Commerce(→`enabled: false`), DFAT/CA RSS 타임아웃·실패(HTML PENDING·`pipeline_default: false`).
- 다음 작업: `fetch_federal_register.py`(선택 `--with-federal-register`) + White House 공통 스키마/dedupe 정렬. 패킷 C·Alert/예측·DB/대시보드/LLM 금지.
- 주의할 점: Control Tower 소유 `DATA_COLLECTION_GUIDE`/`PROJECT_PLAN` 본문 미수정. API 키를 registry·영수증에 넣지 않음.

2026-10-29 [Cursor Agent / automation-anomaly-scanner-review]
- 한 일: ANTIGRAVITY가 이미 `done`으로 표시한 `scripts/automation/` 초안을 검증·보강함. 문서 경로 깨짐(`\x07uto_...`) 수정, 보스포루스 threat 강제 High 제거, CRITICAL SPIKE 등 Alert Level 오인 배지를 `ANOMALY_*`로 교체, Notion 제목을 `🚨 [무인자동탐지] YYYY-MM-DD 신규 리스크 징후 브리프`로 고정(`title_override`), 영수증에 `alert_level_set=false` 명시.
- 바꾼 파일: `scripts/automation/auto_anomaly_scanner.py`, `scripts/automation/preprocess_signals.py`, `scripts/notion/publish_notion_report.py`, `docs/current/DATA_COLLECTION_ROADMAP.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `AGENT_SYNC.md`.
- 확인한 것: `py_compile` 통과. `python scripts/automation/auto_anomaly_scanner.py --dry-run` — 노이즈 2건 배제, 10→6 클러스터, 핫스팟 3건, `data/automation/anomalies_latest.json`·`reports/anomaly_detection/anomaly_brief_*.md` 생성. 기본 `run_pipeline.py` 미연결·GDELT Cloud 미호출. `git pull`은 현재 브랜치(`cursor/local-sync-20261028`)에 upstream 없어 `git fetch origin main`만 수행.
- 다음 작업: (선택) `--with-anomaly-scan` 플래그로 파이프라인 연결, 실제 GDELT DOC 429 대비 캐시 정책, Notion `--publish-notion` 실발행은 토큰 있을 때만.
- 주의할 점: Anomaly Score ≠ Alert Level. Streamlit·LLM 경보 산식·DB 스키마는 미수정. 단일 출처로 경보 격상 금지.

2026-10-29 [ANTIGRAVITY / automation-anomaly-scanner]
- 한 일: 무인 글로벌 이상 징후 스캐너 및 지능형 4단계 전처리 파이프라인 초안 구축.
  1. `scripts/automation/auto_anomaly_scanner.py`: GDELT 2.0 DOC·Google Trends·4대 해협 스캔, Z-Score/Anomaly Score.
  2. `scripts/automation/preprocess_signals.py`: 노이즈 필터·시맨틱 중복 제거·해협/공급망 엔티티 정규화.
  3. Notion `--publish-notion` 연동 및 문서화.
- 바꾼 파일: `scripts/automation/*`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `docs/current/DATA_COLLECTION_ROADMAP.md`, `AGENT_SYNC.md`.
- 확인한 것: dry-run 및 Notion 퍼블리싱 시도.
- 다음 작업: 정기 스케줄러 또는 `run_pipeline.py` 선택 플래그 연동.
- 주의할 점: 무인 탐지 결과는 `UNVERIFIED` 유지, 단일 출처만으로 경보 격상 금지.


2026-10-28 [ANTIGRAVITY / notion-integration]
- 한 일: Notion 3대 연동 체계 구축 및 시운전 완료. 1) .env 및 NotionClient 기반 표준 API 래퍼, 2) AGENT_SYNC.md 작업 보드 동기화 모듈(DB 자동 생성 기능 포함), 3) 최신 조기경보 리포트 퍼블리싱 모듈, 4) Antigravity 전용 Notion MCP 설정 파일(~/.gemini/config/mcp_config.json) 생성, 5) notion_manager.py CLI 점검 도구 작성.
- 바꾼 파일: `scripts/notion/notion_client_base.py`, `scripts/notion/sync_notion_board.py`, `scripts/notion/publish_notion_report.py`, `scripts/notion/notion_manager.py`, `docs/current/NOTION_INTEGRATION_GUIDE.md`, `~/.gemini/config/mcp_config.json`, `AGENT_SYNC.md`, `PROJECT_CONTEXT.md`, `README.md`.
- 확인한 것: `notion_manager.py --check` 봇 인증(international analysis) 성공. `notion_manager.py --sync-board`로 허브 하위에 작업 보드 DB(407de224-b441-818c-b033-cb6cf4ad5352) 자동 생성 및 16건 등록 완료. `notion_manager.py --publish-report`로 최신 리스크 브리프 블록 변환 발행 완료.
- 다음 작업: scripts/run_pipeline.py에 --sync-notion 플래그 정식 편입 완료. 파이프라인(--only-db --sync-notion) 실행 시 DB 적재·대시보드 생성 후 Notion 보드(16건) 및 최신 브리프 자동 퍼블리싱 검증 완료. 지도교수 면담자료(PROJECT_ADVISOR_MEETING_BRIEF.md)도 Notion 하위 페이지로 발행 완결.
- 주의할 점: 토큰 및 비밀번호는 .env에 유지하며 .gitignore로 GitHub 커밋에서 엄격히 차단됨.

2026-10-28 [Cursor / dashboard-report]
- 한 일: 지정 문서 8종 정독. HTML 대시보드 Information 축 과장 표현을 교정하고 `generate_dashboard_v2.py`로 재생성.
- 바꾼 파일: `scripts/dashboard/generate_dashboard_v2.py`, `output/dashboard/index.html`, `output/dashboard/dashboard_latest.html`, `AGENT_SYNC.md`.
- 확인한 것:
  1. Streamlit(`scripts/dashboard/streamlit_dashboard.py`)은 Active Work Board상 ANTIGRAVITY `in-progress` → 이번 세션 비접촉.
  2. 공식 뷰에 운영 행 1건 표시: `RSS_RUSSIA` Critical / `human_review_required` / `PARTIALLY_CONFIRMED` (임의 경보 생성 아님).
  3. Telegram 하드코딩 Critical 뱃지·“국민 체감 불안도”·ENERGY `WATCH 후보` 제거. SNS/Trends는 온라인 정보환경 신호로 표기.
  4. `python scripts/dashboard/generate_dashboard_v2.py` 성공. index/latest 갱신(2026-10-28 17:07).
- 다음 작업: `v_alert_evidence_trace`를 `alert_event_id`로 경보 카드에 연결. 보고서 제목/요약을 “조기경보 근거”로 유지 점검. Streamlit 5축은 ANTIGRAVITY 소유권 해제 후.
- 주의할 점: Alert Level 임계값·DB 스키마·수집기·`SESSION_PROMPTS.md`·Streamlit 비접촉. `git add .` 금지(mediacloud·source_registry·DB-evidence 변경과 분리).

2026-10-28 [Cursor / DB-evidence · 재검증]
- 한 일: 세션 프롬프트 문서 정독 후 기존 writer·fixture·공식 뷰를 재검증. 신규 코드 변경 없음.
- 읽은 파일: `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`, `docs/current/DATABASE_SETUP.md`, `docs/current/VALIDATION_PLAN.md`. `docs/current/DATABASE_VALIDATION_SESSION_PROMPT.md`는 없음(`SESSION_PROMPTS.md` §4 + 지시문 대체).
- 확인한 것: fixture `TEST-FIXTURE-20261010-00000001` verify OK·성과 뷰 0건. 운영 run=`RS-20261027143228-3f787bb6` / 대시보드=`RSS_RUSSIA` CRITICAL held_for_review. 뷰 counts current=1 evidence=6 gap=1 validation=5. `load_validation_audit --dry-run`은 중복 1건 skip. 품질 정리 스크립트는 dry-run·`data_quality_audit` 경로 유지.
- 다음 작업: LLM/scoring이 `evidence_writer.save_scoring_run` 호출. 미커밋 DB 파일(`evidence_writer.py` 등)은 mediacloud·source_registry와 분리 커밋.
- 주의할 점: ANTIGRAVITY 소유 Streamlit/LLM 파일·수집기·`review_log.csv`·`REPLACE INTO`·`SESSION_PROMPTS.md` 비접촉. TEST fixture를 precision으로 보고하지 말 것.

2026-10-28 [Cursor Agent / data-collection · source-registry]
- 한 일: `config/source_registry/` 초안 작성(SCHEMA + government/expert/local_media/opinion/customs YAML). 백악관 RSS vs `gov_announcements_collector` 공통 원시 필드·URL dedupe 규칙을 아키텍처 문서에 명시. Media Cloud는 기존 갱신 상태를 유지·문서 교차참조만.
- 바꾼 파일: `config/source_registry/*`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `AGENT_SYNC.md`.
- 확인한 것: YAML/스키마 초안 존재; 유료·쿼터·PENDING 센서는 `pipeline_default:false` 또는 `enabled:false`; DB/Streamlit/LLM 파일 비접촉; `docs/SESSION_PROMPTS.md` 미수정.
- 다음 작업: (1) expert/gov 수집기가 registry YAML을 읽도록 이관, (2) `MEDIACLOUD_API_KEY` 소량 프로브(선택), (3) 항공/파나마/세관/X는 라이선스 확인 후 개별 구현.
- 주의할 점: 기본 `--collect-only`에서 GDELT Cloud·Media Cloud·ACLED·Event Registry·White House를 자동 호출하지 않음. DB-evidence 미커밋 파일과 커밋을 섞지 말 것.

2026-10-28 [Cursor Agent / data-collection · Media Cloud]
- 한 일: Media Cloud 공식 Search API 호스트·인증을 재확인하고 `fetch_mediacloud.py`를 `https://search.mediacloud.org/api/` + `Authorization: Token` + `cs`/`ss` 필수로 갱신함. 기본 파이프라인에는 연결하지 않음.
- 바꾼 파일: `scripts/collection/fetch_mediacloud.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `AGENT_SYNC.md`.
- 확인한 것: `py_compile` 통과; 키 부재 시 `AUTH_REQUIRED` 영수증; `GET /api/version` HTTP 200; `api.mediacloud.org` DNS 실패; `git diff --check` 통과; 영수증에 키/헤더 값 없음. 원격 브랜치 `cursor/mediacloud-api-notes-8f9f`의 문서 메모와 일치.
- 다음 작업: (1) `MEDIACLOUD_API_KEY` 설정 후 `--limit 3` 소량 프로브, (2) `config/source_registry/` 초안(`source_role`/`required`/`fallback`/`license_access_note`), (3) 백악관 RSS vs `gov_announcements_collector` 공통 원시 스키마·URL 중복 제거 규칙 문서화. 항공/파나마/세관/X는 접근·라이선스 확인 전 미구현.
- 주의할 점: Media Cloud·ACLED·Event Registry·GDELT Cloud는 기본 `--collect-only`에서 호출하지 않는다. 단일 출처로 Alert Level을 올리지 않는다. `docs/SESSION_PROMPTS.md`는 덮어쓰지 않음. Streamlit·LLM·DB 스키마 파일은 타 세션 소유.

2026-10-02 [Codex / Markdown 정합성 정리]
- 한 일: 제어문자 제거, Active Work Board 중복 행 정리, 센서 분류·감사 템플릿 정합성 보정.
- 바꾼 파일: `AGENT_SYNC.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `project-handoff.md`.
- 확인한 것: 예시 감사 케이스가 시뮬레이션 템플릿임을 표시했고, 시장 지표를 직접 센서가 아닌 영향 프록시로 분류함.
- 다음 작업: 센서별 실제 수집 결과와 감사 케이스를 채운 뒤 `pending_review`를 사람 검수 결과로 교체.
- 주의할 점: 과거 handoff는 역사 기록으로 보존했으며, 현재 작업 보드만 활성 상태로 정리함.

2026-10-02 [ANTIGRAVITY / db-views & pipeline 연동 완결]
- 한 일:
  1. **해협 센서 및 공급망 교차검증 MySQL 테이블(4개) 및 전용 적재기(`scripts/load_cross_verification_to_db.py`) 구현**:
     - `maritime_chokepoint_signals`: 4대 해협(홍해, 호르무즈, 대만, 말라카) 우회지연·전쟁보험료 적재 (4건).
     - `maritime_market_proxies`: BDRY, ZIM, FRO, 브렌트유 등 7개 시장 지표 적재 (7건).
     - `cross_verified_events`: 11개 GDELT 공급망 사건 및 교차검증 상태 적재 (11건).
     - `cross_verified_evidence`: 각 사건별 4대 독립 계통 근거 상세 적재 (33건).
  2. **조기경보 공급망 MySQL 분석 뷰(2개) 구축 (`scripts/create_views.sql`)**:
     - `v_cross_verified_events_summary`: 복수 계통 교차검증된 공급망 사건의 우선순위 랭킹 및 집계 뷰.
     - `v_chokepoint_supply_chain_radar`: 4대 해협의 전쟁보험료 할증과 유조선사(FRO +21.12% 급등) 등 시장 프록시를 결합한 공급망 레이더 뷰.
  3. **대시보드(`scripts/generate_dashboard_v2.py`) DB 뷰 우선 연동**:
     - 대시보드 생성 시 MySQL DB 연결이 존재할 경우 `v_cross_verified_events_summary` 뷰에서 최신 검증 사건을 쿼리하여 렌더링하고, DB 부재 시 파일로 무중단 폴백하는 이중 안정성 구조 구현.
  4. **전체 오케스트레이터 파이프라인(`scripts/run_pipeline.py`) 정식 편입**:
     - `--skip-chokepoints`, `--skip-cross-verification` 플래그 추가.
     - `run_pipeline.py --only-db` 실행 시 DB 집계(`build_database.py`), 해협/교차검증 DB 동기화(`load_cross_verification_to_db.py`), 대시보드 생성(`generate_dashboard_v2.py`)이 0.1분 내 일괄 완주됨을 실증 검증 완료.
- 바꾼 파일: `scripts/load_cross_verification_to_db.py`, `scripts/create_views.sql`, `scripts/run_pipeline.py`, `scripts/generate_dashboard_v2.py`, `docs/current/DATABASE_SETUP.md`, `AGENT_SYNC.md`, `project-handoff.md`
- 확인한 것:
  - `python scripts/run_pipeline.py --only-db`: 3단계 전체 0건 에러 정상 완주 확인.
  - `SHOW TABLES` 및 뷰 쿼리 결과 MySQL 내 4대 테이블 및 12개 뷰 정상 작동 확인.
- 다음 작업 (다른 세션/Codex 인수인계):
  1. [DB/저장소 담당 세션(Codex)]: 기존 원본 테이블(analysis_runs 등)과 build_database.py는 보존되었으므로, 신규 생성된 4대 테이블/2대 뷰의 DDL 및 데이터 정합성을 검토하고, git status의 untracked/modified 파일들을 논리적 커밋 단위로 정리/분리.
  2. [오픈소스 LLM 담당 세션]: data/local_opinions/에 수집된 비영어 로컬 텍스트(대만 PTT, 중국 핀충)를 다국어 LLM 분석 프롬프트에 연결하여 감성/정부발표 괴리 점수 산출 파이프라인 연계.
- 주의할 점: MySQL의 `v_cross_verified_events_summary` 뷰는 단일 출처 사건의 경보 상승을 차단하는 가드레일(single_source_elevate_forbidden)을 내장하고 있으므로, 임의로 임계값을 완화하지 말 것. run_pipeline.py는 기존 파이프라인 단계를 온전히 보존한 채 추가 단계만 배치하였음.

2026-10-02 [ANTIGRAVITY / audit & cross-verification-dashboard-sync 완결]
- 한 일:
  1. **교차검증 데이터 정량 감사 및 결함 수정 (`scripts/cross_verify_events.py`)**:
     - 기존의 무차별 일괄 매칭 결함(11건 전체에 4개 채널이 매칭되어 100% WARNING으로 치솟던 False Corroboration 문제)을 수정하여, 지리·토픽 및 시간창(±72h) 일치 시에만 결합하도록 정밀화함.
     - 결과: `CROSS_VERIFIED` 9건, `PARTIALLY_CONFIRMED` 1건, `UNVERIFIED` 1건으로 정상 분화.
     - 단순 치안/마약 사건(`Hadramout Coast Guard`)은 독립 채널 미결합 시 `UNVERIFIED` / `NORMAL`로 유지되어 `single_source_elevate_forbidden = True` 가드레일 정상 작동 입증.
     - 누락되었던 `source_url`, `observed_at`, `published_at`, `license_note`, `is_partial_probe` 메타데이터 100% 보존.
  2. **조기경보 센서 3계층(직접/교차검증/보조) 및 메타데이터 평가 매트릭스 문서화**:
     - `docs/current/DATA_COLLECTION_GUIDE.md`에 지연시간, 커버리지, 편향, 검열, 봇, 조작, 재현성, 라이선스/접근제한 표 구축.
  3. **폐쇄적 정보환경(중국/이란/러시아/북한) 6대 신호 분리 원칙 및 OSINT 윤리/한계 가이드라인 명문화**:
     - 정부 발표 사실 확정 배제(신호 괴리율 도출), SNS를 온라인 환경 신호로 한정, 비공개 그룹 침투/해킹/표적 정보 수집 절대 금지.
  4. **시계열 유효 시간창(GDELT 7일, 해협 24~72h, SNS 48h, 결합 ±72h) 및 중복 제거 규칙 명문화**.
  5. **대시보드(`scripts/generate_dashboard_v2.py`) 연동**:
     - `verification_state`, 경보 후보 단계, 결합 센서 태그, 관측 시각, 1페이지 예산 부분 수집 경고(`complete=false`), 단일 출처 격상 금지 배지를 포함한 `Multi-Channel Cross-Verification Engine` 위젯 신설. `index.html` 0건 에러 정상 렌더링 확인.
  6. **과거 사건 기반 FP/FN 감사 로깅 스키마 제안**:
     - `docs/current/DATA_COLLECTION_GUIDE.md` 및 `data/audit_cases_template.json`에 스키마와 감사 템플릿 2건(검수 대기 사례, 정상 음성 예시) 작성 완료.
- 바꾼 파일: `scripts/cross_verify_events.py`, `data/event_cross_verification/*`, `docs/current/DATA_COLLECTION_GUIDE.md`, `scripts/generate_dashboard_v2.py`, `output/dashboard/index.html`, `data/audit_cases_template.json`, `AGENT_SYNC.md`
- 확인한 것:
  - `python scripts/cross_verify_events.py`: 11건 중 교차검증 9건, 부분확인 1건, 미확인 1건 정상 산출 및 메타데이터 보존 확인.
  - `python scripts/generate_dashboard_v2.py`: 0건 에러로 `index.html` 렌더링 성공.
- 다음 작업: DB 및 LLM 분석 트랙에서 도출된 이슈별 리스크 스코어와 교차검증된 공급망 사건 후보를 정식 결합하는 뷰 생성.
- 주의할 점: 다른 AI 도구(Codex 등)는 GDELT Cloud 쿼리 시 1페이지 예산(`complete=false`) 상태를 전체 데이터로 해석하지 말고, 단일 사건으로 Alert Level을 임의 상향하지 말 것.

2026-10-02 [ANTIGRAVITY / maritime-chokepoints & cross-verification 구현 완결]
- 한 일: `DATA_COLLECTION_SESSION_PROMPT.md`의 우선순위 1번과 2번을 순차적으로 완결함.
  1. **해협·항만 및 해상 운임·에너지 센서 수집기(`scripts/fetch_maritime_chokepoints.py`) 구현**:
     - 4대 핵심 길목(바브엘만데브 홍해, 호르무즈 해협, 대만 해협, 말라카 해협)의 물리적 프로필, 희망봉 우회 지연일수, 전쟁보험료 할증, AIS 공백/스푸핑 불확실성을 모델링.
     - 발틱 벌크선(BDRY), 컨테이너 정기선사(ZIM, AMKBY/Maersk), 원유 유조선사(FRO/Frontline), 브렌트유(BZ=F), WTI(CL=F), 천연가스(NG=F) 실시간 프록시 수집 완료.
     - 원유 유조선사(FRO) 월간 +21.12% 급등(CRITICAL_SPIKE) 포착.
     - `data/maritime_chokepoints/maritime_latest.csv` 및 `maritime_summary.json` 저장.
  2. **GDELT Cloud 사건 및 복수 계통 신호 시계열 교차검증기(`scripts/cross_verify_events.py`) 구현**:
     - GDELT Cloud v2 사건(일반 사건 + `supply_chain_watch_latest.json` 공급망 후보 10건) 총 11건을 로드.
     - 해협 리스크 + 해상 운임/유조선 시장 + 로컬 여론 + 무장단체(후티/IRGC) 텔레그램 주장과 교차검증 수행.
     - 단일 GDELT 사건으로 Alert Level을 격상하지 않는 안전 원칙(`single_source_elevate_forbidden = True`) 강제.
     - 독립 채널 4개(해협 인프라, 운임 시장, 로컬 여론, 텔레그램 성명)가 일치한 홍해/호르무즈 사건들에 대해 `verification_state: CROSS_VERIFIED`, `alert_candidate_level: WARNING`을 산출하고 `data/event_cross_verification/`에 적재.
- 바꾼 파일: `scripts/fetch_maritime_chokepoints.py`, `scripts/cross_verify_events.py`, `data/maritime_chokepoints/*`, `data/event_cross_verification/*`, `AGENT_SYNC.md`, `project-handoff.md`
- 확인한 것:
  - `python scripts/fetch_maritime_chokepoints.py`: 7개 시장 지표 및 4개 해협 종합 평가 0건 에러 정상 저장.
  - `python scripts/cross_verify_events.py`: 11개 GDELT 사건 교차검증 0건 에러 정상 완료.
- 다음 작업: 교차검증 산출물(`verification_latest.json`)을 대시보드(`scripts/generate_dashboard_v2.py`)의 근거 추적 및 Alert Level 렌더링 카드에 결합.

2026-09-29 [ANTIGRAVITY / data-collection & dashboard 해외 여론 대안 센서 구축 및 대시보드 연동 완결]
- 한 일:
  1. 레딧의 HTTP 429 차단 한계를 극복하기 위해 검열 우회 및 차단 없는 5대 대안 센서 통합 수집기(`scripts/fetch_local_opinions.py`) 개발 완료 (대만 PTT, 중국 핀충, 블루스카이 API, 구글 뉴스 로컬 RSS, 텔레그램 OSINT). 44건 실시간 정상 적재.
  2. 구글 트렌드 위험 키워드 지표 수집기(`scripts/fetch_google_trends.py`) 실증 가동 (러시아 평화협상 x7.66 급등, 군 피해 x7.31 급등, 사우디 후티 x2.21 급등 포착).
  3. 전체 파이프라인(`scripts/run_pipeline.py`)에 구글 트렌드 및 5대 로컬 센서 수집 단계 정식 편입 (`--skip-trends`, `--skip-local-opinions` 플래그 지원).
  4. 단일 웹 대시보드(`scripts/generate_dashboard_v2.py` → `output/dashboard/index.html`)에 [구글 트렌드 위험 행동 지표] 및 [레딧 대체 5대 로컬 여론 스트림] 전용 위젯 섹션 신설 및 시각화 연동 완료.
- 바꾼 파일: `scripts/fetch_local_opinions.py`, `scripts/fetch_google_trends.py`, `scripts/generate_dashboard_v2.py`, `scripts/run_pipeline.py`, `output/dashboard/index.html`, `data/local_opinions/*`, `data/google_trends/*`, `AGENT_SYNC.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/SESSION_PROMPTS.md`, `project-handoff.md`
- 확인한 것:
  - `python scripts/fetch_local_opinions.py` 실행 시 5개 플랫폼 44건 오류 없이 `data/local_opinions/`에 저장됨.
  - `python scripts/generate_dashboard_v2.py` 실행 시 PTT, 핀충, 블루스카이, 구글뉴스, 텔레그램, 구글트렌드 카드가 균형 배치되어 `index.html`에 완전 렌더링됨.
  - `python scripts/run_pipeline.py --only-db` 실행 시 DB 집계부터 대시보드 생성까지 0.1분 내 무장애 정상 완주 확인.
- 다음 작업: 새로 유입된 로컬 여론 텍스트(대만 PTT 양안 이슈, 중국 핀충 경제 불만)를 다국어 LLM(Qwen2.5/Falcon3) 분석 프롬프트와 연결하여 이슈별 경보 등급 산출 파이프라인에 가중치로 반영.
- 주의할 점: 레딧 Atom 피드는 반복 요청 시 429 차단 위험이 크므로 대안 센서(`fetch_local_opinions.py`)를 기본값으로 유지할 것.

2026-09-28 [ANTIGRAVITY / dashboard·reports 조기경보 산출물 정리]
- 한 일: PROJECT_CONTEXT.md와 AGENT_SYNC.md를 검토하여 현재 조기경보 방향(Alert Level, 위험 징후, 근거, 검증 상태)과 세션 분업 규칙을 파악함. scripts/generate_dashboard_v2.py의 금융 프록시 부동소수점 예외(safe_float 미처리로 인한 crash) 및 fetch_signal_gap_data 예외 처리 결함을 수정하고 대시보드(output/dashboard/index.html)와 공식 보고서(Word/PDF) 생성 파이프라인 정상 가동을 확인 및 검증함.
- 바꾼 파일: AGENT_SYNC.md, scripts/generate_dashboard_v2.py, reports/issues/docx/* (5종), reports/issues/pdf/* (6종)
- 확인한 것: git pull 결과 원격 최신 상태(Already up to date). scripts/generate_dashboard_v2.py 실행 결과 21개 이슈, 정부 발표 462건, 기사 로그 518건을 집계하여 index.html이 정상 렌더링됨. docx_report_generator.py 및 pdf_report_generator.py도 0건 에러로 완전 렌더링되어 DB(analysis_reports) 및 지정 폴더(분석보고서/)에 동기화됨.
- 다음 작업: DB/LLM 트랙에서 v_early_warning_dashboard 또는 risk_alert_status 뷰·테이블이 구현되면, EARLY_WARNING_SNAPSHOT_QUERY 환경변수 또는 스키마 조인을 통해 대시보드 상단의 '확인 필요' 상태를 승인된 Alert Level(Normal, Watch, Warning, Critical) 데이터로 정식 결합.
- 주의할 점: 대시보드 생성기에서 Alert Level을 기사 수나 관심도로 임의 추론(Inference)하지 않고, DB/분석 트랙의 승인된 스냅샷 부재 시 '확인 필요' 상태를 유지해야 함.

2026-09-28 [Codex / session sync 및 충돌 점검]
- 한 일: `git pull`로 원격 최신 상태를 확인하고 `git status --short`, `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`를 검토함.
- 바꾼 파일: `AGENT_SYNC.md`에 본 세션 작업 행을 추가함.
- 확인한 것: 원격은 `Already up to date`; 시작 시 수정 파일은 `AGENT_SYNC.md` 하나였음. ANTIGRAVITY가 같은 파일을 `in-progress`로 보유 중이어서 문서 공동 수정 충돌 가능성이 있음.
- 다음 작업: 별도 기능 작업 전 ANTIGRAVITY의 `AGENT_SYNC.md` 변경 완료 여부를 재확인하고, 코드 파일은 소유권이 명확한 경우에만 수정함.
- 주의할 점: 예측·챗봇 문서는 이력으로만 취급하며, 현재 산출물은 공급망·지정학 리스크 조기경보 시스템임.

2026-09-28 [Codex / information-environment 및 데이터 수집 문서]
- 한 일: PROJECT_CONTEXT.md와 AGENT_SYNC.md를 읽고, 원격 최신 상태를 동기화한 뒤 현재 조기경보 방향과 정보환경 프로토타입 작업 상태를 확인함.
- 바꾼 파일: 이 세션에서는 AGENT_SYNC.md만 갱신함. 정보환경·수집 기준의 본문과 프로필 파일은 기존 작업 결과를 확인함.
- 확인한 것: `git pull` 결과 `Already up to date`; 시작 시 `git status --short`는 깨끗함. Active Work Board에서 ANTIGRAVITY는 AGENT_SYNC.md만 담당 중이며, 본 영역과 직접 겹치는 코드 작업자는 확인되지 않음.
- 다음 작업: 정보환경 프로필을 실제 수집기 선택·경보 메타데이터에 연결하기 전, 국가별 출처 레지스트리와 검증 상태 필드를 확정해야 함.
- 주의할 점: 예측·챗봇 문서는 이력으로만 취급한다. 정보환경 등급은 국가의 진실성 평가가 아니며, 공급망 영향도와 정보 관측 가능성을 한 점수로 합치지 않는다.

## File Ownership Rule

작업을 시작하기 전에 아래를 확인한다.

1. `git status --short`로 이미 바뀐 파일을 확인한다.
2. 이 파일의 Active Work Board에서 다른 도구가 같은 파일을 맡고 있는지 확인한다.
3. 같은 파일을 수정해야 하면 먼저 현재 작업자의 결과를 읽고 이어서 수정한다.
4. 단순 문서 작업과 코드 작업을 한 커밋에 섞지 않는다.

## Handoff Rule

작업이 끝나면 아래 형식으로 이 파일 또는 `project-handoff.md`에 짧게 남긴다.

```text
YYYY-MM-DD [도구명 / 담당영역]
- 한 일:
- 바꾼 파일:
- 확인한 것:
- 다음 작업:
- 주의할 점:
```

짧은 작업은 이 파일에 남기고, 중요한 방향 전환이나 긴 작업 이력은 `project-handoff.md`에 남긴다.

## Historical Handoff Notes

2026-09-28 [Codex / project-context·session-audit]
- 한 일: `git pull`과 `git status --short`를 실행하고 `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`를 읽어 현재 방향과 병행 세션 상태를 확인함.
- 바꾼 파일: `AGENT_SYNC.md`에 본 작업의 조율 전용 담당 행을 추가함.
- 확인한 것: 원격은 최신 상태였고, 작업 트리에는 `AGENT_SYNC.md` 변경이 이미 있었음. ANTIGRAVITY와 다른 Codex 작업이 `AGENT_SYNC.md`를 공유하므로 충돌 가능성이 있음. 현재 프로젝트의 기준은 공급망·지정학 리스크 조기경보이며 예측/챗봇 문서는 이력임.
- 다음 작업: 정보환경·데이터 수집 문서 작업은 기존 담당 세션의 변경을 먼저 확인한 뒤 진행할 것.
- 주의할 점: `AGENT_SYNC.md`를 추가 수정할 때는 기존 Active Work Board 행과 Recent Handoff Notes를 덮어쓰지 말고 최소 패치만 적용할 것.

## Prompt for ANTIGRAVITY

ANTIGRAVITY에 새 작업을 맡길 때는 아래 문장을 먼저 붙인다.

```text
먼저 PROJECT_CONTEXT.md와 AGENT_SYNC.md를 읽고 현재 프로젝트 방향과 다른 AI 세션의 작업 상태를 파악해줘.

이 프로젝트는 국제정세 예측 시스템이 아니라 공급망·지정학 리스크 조기경보 시스템이다. 예전 예측/챗봇 문서는 docs/history 또는 docs/archive의 이력으로만 봐.

작업 시작 전 git status --short를 확인하고, AGENT_SYNC.md의 Active Work Board에 네가 맡을 영역과 파일을 기록해줘. 이미 다른 도구가 수정 중인 파일은 충돌 가능성을 먼저 보고해줘.
```

## Historical Handoffs

2026-10-04 [Codex / dashboard balanced-watchboard implementation]
- 한 일: Figma `Balanced Watchboard` 시안의 5대 감시축 균형 카드와 비상 배너 구조를 HTML 대시보드에 반영함. Alert Level은 공식 DB 뷰 데이터만 사용하도록 유지함.
- 바꾼 파일: `scripts/dashboard/generate_dashboard_v2.py`, 생성 산출물 `output/dashboard/index.html` 및 최신본.
- 확인한 것: Python 컴파일 및 `python scripts/dashboard/generate_dashboard_v2.py` 실행 성공. HTML에서 `MARITIME`, `ENERGY`, `INFORMATION`, `FINANCE / TRADE`, `STATE / ACTOR` 5개 카드와 `NO SINGLE-SOURCE ESCALATION` 문구 확인.
- 다음 작업: `scripts/dashboard/streamlit_dashboard.py`는 ANTIGRAVITY가 in-progress 소유 중이므로 별도 세션에서 동일한 5축 구조를 반영할 것.
- 주의할 점: `UNVERIFIED`·`PARTIALLY_CONFIRMED`·`CROSS_VERIFIED`를 구분하고, `complete=false` 부분 수집과 공개 주장 데이터를 확정 사실로 표시하지 않는다.

2026-10-10 [Codex / official dashboard alert-view connection check]
- 한 일: `scripts/dashboard/generate_dashboard_v2.py`가 공식 뷰 `v_dashboard_current_alerts`의 연결 실패와 빈 스냅샷을 구분하도록 보완함.
- 확인한 것: MySQL 연결 성공, 공식 뷰 존재 확인. 현재 `scoring_runs`, `risk_signal_scores`, `signal_gap_snapshots`, `alert_events`가 모두 0건이라 공식 경보 행은 아직 없음. 대시보드는 임의 경보를 만들지 않고 `공식 경보 뷰 연결됨 · 최신 산출 스냅샷 없음`으로 표시함.
- 다음 작업: DB/LLM 담당 세션에서 완료된 scoring run과 alert event를 공식 뷰에 적재한 뒤 대시보드를 재생성하고, `v_alert_evidence_trace` 근거 연결을 검증할 것.
- 주의할 점: 현재 화면의 `확인 필요`는 데이터 부족 상태이며 Alert Level이 아니다. `scripts/dashboard/streamlit_dashboard.py`는 ANTIGRAVITY 소유 파일이므로 별도 조율 없이 수정하지 않음.

2026-09-28 [Codex / coordination · video-prototype handoff]
- 한 일: 최신 원격 상태, 현재 조기경보 방향, 작업판과 영상 분석 프로토타입의 추적 상태를 확인했다.
- 바꾼 파일: `AGENT_SYNC.md`.
- 확인한 것: `git pull --ff-only`은 최신 상태였고 작업 트리는 깨끗했다. `scripts/analyze_video_prototype.py`는 Git 추적 상태다.
- 다음 작업: 영상 분석은 감정·의도 판정이 아닌, 위험 신호 검토를 위한 시간 코드 근거 탐색 기능으로만 확장한다.
- 주의할 점: ANTIGRAVITY가 `AGENT_SYNC.md`를 `in-progress`로 보유 중이므로, 다음 작업 전 해당 행의 상태를 다시 확인한다.

2026-09-28 [Codex / sync · repository-state audit]
- 한 일: `PROJECT_CONTEXT.md`와 `AGENT_SYNC.md`를 읽고 `git pull --ff-only` 및 `git status --short`를 실행함.
- 바꾼 파일: `AGENT_SYNC.md`에 작업 행과 충돌 주의 기록을 최소 추가함.
- 확인한 것: 원격은 `Already up to date`; 시작 시 작업 트리에는 `AGENT_SYNC.md`만 수정 상태였고, 기존 수정은 다른 세션의 작업 보드·인수인계 내용으로 확인함.
- 다음 작업: 실제 구현을 시작할 경우 먼저 파일별 Active Work Board 소유권을 다시 확인하고, ANTIGRAVITY의 `AGENT_SYNC.md` 작업이 끝난 뒤 보드 중복 행을 정리함.
- 주의할 점: `AGENT_SYNC.md`는 현재 다른 세션과 공유 수정 중인 파일이므로, 이후 변경은 최소 범위로 유지하고 별도 커밋에서 충돌을 확인해야 함.

2026-09-28 [ANTIGRAVITY / sync · conflict-audit]
- 한 일: `PROJECT_CONTEXT.md`와 `AGENT_SYNC.md` 정독, `git pull` 실행, `git status --short` 확인, Active Work Board 갱신 및 세션 간 충돌 가능성 점검.
- 바꾼 파일: `AGENT_SYNC.md`.
- 확인한 것: `git pull` 최신 상태(`Already up to date`). 작업 트리에서 유일하게 변경 중인 파일은 세션 공유 파일인 `AGENT_SYNC.md`뿐이며, 다른 코드 및 데이터 파일은 커밋 완료되어 현재 코드 레벨의 직접적 충돌은 없음.
- 다음 작업: 구체적인 구현 과업(대시보드 UI/차트 고도화, 수집 파이프라인 확장 등) 지정 시 해당 파일 소유권을 Active Work Board에 등록 후 구현 착수.
- 주의할 점: 조기경보 시스템(Early-Warning System) 정체성을 유지하며, 과거 예측/챗봇 문서는 이력으로만 참조할 것.


2026-09-28 [ANTIGRAVITY / session-sync 및 충돌 점검]
- 한 일: `PROJECT_CONTEXT.md`와 `AGENT_SYNC.md`를 읽어 현재 방향(공급망·지정학 리스크 조기경보)과 세션 분업 상태를 확인함. `git pull` 및 `git status --short`를 수행함.
- 바꾼 파일: `AGENT_SYNC.md`.
- 확인한 것: `git pull` 결과 최신(`Already up to date`), `git status --short` 상 `AGENT_SYNC.md`만 수정 상태임. 다른 세션(Codex)이 `AGENT_SYNC.md`에 작업 로그를 기록 중이었으며, 현재 코드나 스크립트 파일 충돌은 없음.
- 다음 작업: 사용자로부터 구체적인 구현/개선 작업(UI/대시보드 개선, 수집기/파이프라인 실행 점검 등) 지시 대기.
- 주의할 점: 이전 예측·챗봇 문서는 단순 이력(docs/history, docs/archive)으로 취급함. Codex가 담당하는 영역(저장소 구조 정리, DB/스크립트 리팩토링 등)과 파일 소유권이 겹치지 않도록 주의.

2026-10-13 [Codex / GDELT Cloud QU 안전장치]
- 한 일: 학술 계정 월 5,000 QU를 기준으로 GDELT Cloud 호출을 기본 비활성화하고, 명시적 선택 실행에만 로컬 월·일 안전상한과 요청 간격을 적용했다.
- 바꾼 파일: `scripts/collection/gdelt_cloud_budget.py`, `scripts/collection/fetch_gdelt_cloud_events.py`, `scripts/run_pipeline.py`, `.gitignore`, `PROJECT_CONTEXT.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/DATA_COLLECTION_SESSION_PROMPT.md`.
- 확인한 것: Python 컴파일, 파이프라인·수집기 도움말, 1 QU 초과 시 로컬 차단 동작, `git diff --check` 통과. 실제 API 호출은 비용 안전을 위해 실행하지 않았다.
- 다음 작업: GDELT Cloud Usage 화면과 `quota_state.json`을 주기적으로 대조하고, 필요 시 월·일 안전상한을 더 낮춘다.
- 주의할 점: 로컬 미터는 청구 시스템이 아니며 실제 사용량은 GDELT Cloud Usage 화면이 기준이다. API 키·Authorization 헤더는 로그·커밋에 남기지 않는다.

2026-10-15 [Codex / White House official RSS collector]
- 한 일: 백악관 공식 Releases RSS를 기본 경로로 수집하고, 선택적으로 사이트맵에서 누락 URL을 제한 발견하는 초안 수집기를 추가했다.
- 바꾼 파일: `scripts/collection/fetch_whitehouse_official.py`, `scripts/run_pipeline.py`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `docs/current/DATA_COLLECTION_SESSION_PROMPT.md`, `docs/current/ANTIGRAVITY_WHITEHOUSE_HANDOFF_PROMPT.md`.
- 확인한 것: 최근 1일·최대 3건 RSS 실행 성공, `data/whitehouse_official/whitehouse_latest.json`과 `rss_latest.xml` 저장, Python 컴파일 및 `--with-whitehouse` 도움말 확인.
- 다음 작업: 문서 유형별 RSS/HTML 본문 필드와 중복 제거 규칙을 검토한 뒤 공식 발표 공통 스키마에 연결한다.
- 주의할 점: 백악관 발표는 공식 입장 신호이지 사실 확정이 아니다. `--with-whitehouse`는 선택 실행이며 robots.txt와 요청 제한을 준수한다.


2026-09-28 [ANTIGRAVITY / llm-analysis · early-warning-alert sync]
- 한 일: `PROJECT_CONTEXT.md`와 `AGENT_SYNC.md` 검토 완료. `git pull` 최신 확인 및 `git status --short` 확인. Active Work Board에 LLM 분석·경보 산식 담당 영역 등록 완료.
- 바꾼 파일: `AGENT_SYNC.md`
- 확인한 것: 원격 최신 상태(`Already up to date`), 작업 트리는 `AGENT_SYNC.md`만 수정 상태이며 코드 파일 충돌 없음.
- 다음 작업: 사용자 요청에 따른 LLM 분석 프롬프트 고도화, 신호 괴리 산식 조정 또는 검수 표본 연동 작업 수행.
- 주의할 점: 미래 사건 예측/발생 확정 표현 배제, 관측 가능한 위험 신호·근거·경보 단계 중심 서술 유지.


2026-09-28 [ANTIGRAVITY / dashboard / ui]
- 한 일: PROJECT_CONTEXT.md 및 AGENT_SYNC.md 정독 완료. 예측 시스템이 아닌 '공급망·지정학 리스크 조기경보 시스템'임을 재숙지함. git pull 및 git status --short 확인 후 작업판에 Dashboard 소유권을 등록함.
- 바꾼 파일: AGENT_SYNC.md
- 확인한 것: git pull은 최신 상태였으며, 다른 세션(Codex)이 AGENT_SYNC.md를 활발히 점검 및 수정 중임을 인지함. 내가 이전에 작성했던 scripts/streamlit_dashboard.py 파일 등은 이미 안전하게 Commit 된 상태임을 확인.
- 다음 작업: 사용자의 추가 지시에 따라 조기경보 대시보드(Streamlit)의 UI 기능 확장 또는 신규 리스크 모니터링 모듈을 개발할 준비 완료.
- 주의할 점: 다른 Codex 세션과 AGENT_SYNC.md 수정 충돌을 피하기 위해 문서 작업은 최소화하고 코드(Dashboard) 고도화에 집중할 것.

2026-10-02 [ANTIGRAVITY(Codex-role) / code-audit & git-commit-grouping]
- 한 일:
  1. git status --short를 통해 작업 트리 분석
  2. 직전 ANTIGRAVITY 세션에서 추가한 해협 수집기, 교차검증기, DB DDL(scripts/create_views.sql), 통합 파이프라인(scripts/run_pipeline.py), 대시보드 등의 소스코드 정합성 검토 (기존 로직 파괴/수정 없이 잘 확장되었음을 확인)
  3. 현재 작업 트리의 변경 사항들을 4개의 논리적 커밋 단위(센서 수집기, 교차검증 엔진, DB/파이프라인, 대시보드/문서)로 분리/설계
- 바꾼 파일: AGENT_SYNC.md
- 확인한 것:
  - 신규 뷰(`v_cross_verified_events_summary`, `v_chokepoint_supply_chain_radar`) 생성 코드가 기존 scripts/create_views.sql에 충돌 없이 안전하게 추가됨.
  -
un_pipeline.py에 --skip-chokepoints, --skip-cross-verification 등 플래그 및 신규 수집/검증/DB 적재 프로세스가 순차적으로 잘 병합됨.
  - 기존 로직이나 사용자 커스텀 코드가 훼손된 정황은 발견되지 않음.
- 다음 작업: 설계한 Git 커밋 가이드라인을 사용자(또는 다른 세션)에게 전달하여 안전하게 버전을 기록(Commit)할 수 있도록 권고.
- 주의할 점: 현재 미추적(untracked)된 디렉토리와 파일들이 매우 많으므로, 한 번에 git add .를 수행하지 말고 제안한 4개의 논리적 그룹에 맞추어 커밋을 분할하는 것이 이력을 깔끔하게 관리하는 방법임.

2026-10-10 [Codex / Python 파이프라인 정리]
- 한 일: 신규 외부 API 수집기 4개를 `scripts/collection/`으로 이동하고 문서 경로를 갱신했다. 57개 Python 파일 인벤토리에서 실제 `run_pipeline.py` 호출 여부를 분류했다.
- 바꾼 파일: `scripts/collection/fetch_{acled,event_registry,gdelt_v2_public,mediacloud}.py`, `scripts/run_pipeline.py`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `docs/current/DATA_COLLECTION_GUIDE.md`.
- 확인한 것: `--collect-only`, `--skip-db`, `--skip-dashboard` 실행 그룹 플래그를 추가했다. 대시보드·교차검증 구현 파일은 수정하지 않았다.
- 다음 작업: ACLED/Event Registry 선택 연결 여부 결정 후 항공·파나마·다국가 세관·X·정부 웹 수집기를 `scripts/collection/`에 개별 구현한다.
- 주의할 점: `prototype_local_expert_sources.py`는 이름과 달리 현재 기본 파이프라인에서 호출된다. `prototype_*` 파일을 이동·삭제할 때는 호출 관계와 다른 세션 소유권을 먼저 재확인한다.

2026-10-10 [Codex / 수집 레인 아키텍처 문서화]
- 한 일: GDELT Cloud·AIS·정부 발표를 FAST, 싱크탱크·현지 언론을 CONTEXT, 공개 여론을 OPINION, 세관·무역·금융·여론조사를 BASELINE으로 분리하는 수집 아키텍처를 문서화했다.
- 바꾼 파일: `docs/current/COLLECTION_PIPELINE_ARCHITECTURE.md`, `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`.
- 확인한 것: 싱크탱크는 registry 기반 단일 수집기로 확장하고, 수집 세션은 원시 데이터·영수증만 전달하며 `verification_state`·Alert Level·LLM 결과는 생성하지 않는 경계를 확정했다.
- 다음 작업: `config/source_registry/` 스키마 작성, 전문가 피드 registry 이관, `fetch_expert_sources.py` 구현, 이후 `run_pipeline.py --group` 지원 추가.
- 주의할 점: LLM 분석·경보 산식 세션은 `claim_type`, orientation, issue_tags를 해석하되 수집 원문과 접근 메모를 덮어쓰지 않는다.
- 2026-10-11 [Codex / tev1 보조 판정 백테스트]
- 한 일: `tev1`을 `/v1/systemone`으로 호출하는 소규모 4건 백테스트를 실행했다.
- 바꾼 파일: `scripts/validation/backtest_tev1.py`, `data/tev1_backtest_results.json`.
- 확인한 것: 4건 모두 호출 성공. 우크라이나·미중 무역은 `CRITICAL`, 대만해협은 `WARNING`, 홍해는 `WATCH`로 판정됐다. 홍해 사례는 `WATCH` 46.3%와 `INSUFFICIENT_EVIDENCE` 37.9%로 불확실성이 높았다.
- 다음 작업: 실제 동결 입력과 사람 검수 라벨을 추가해 10건 이상으로 확대하고, 기존 Risk Signal Score와 불일치 사례를 검수한다.
- 주의할 점: 이번 결과는 시뮬레이션된 구조화 특징에 대한 보조 비교이며 공식 Alert Level이나 정확도 증명이 아니다. `confidence`는 정답 확률이 아니다.

## 2026-10-12 [Codex / 교수님 연구실 면담 및 참여 검토]

- 한 일: 개인 프로젝트를 지도교수님께 설명한 뒤 제안받은 학부연구생·연구실 참여 가능성을 면담 기록으로 정리했다.
- 확인한 것: 후속 미팅은 석사생들의 주제 설정·교수님 컨펌 과정을 관찰하는 자리였으며, 데이터 플랫폼·비정형 데이터 처리·분석 인프라·시스템/아키텍처·파이프라인 설계 역량이 중요하게 언급되었다.
- 현재 상태: 연구실 참여는 확정이 아니라 검토 중이다. 개인 국제정세 조기경보 프로젝트와 연구실 프로젝트는 별개의 활동으로 유지한다.
- 다음 작업: 주당 시간, 역할, 활동 기간, 지도 방식, 성과 인정, 데이터·코드·AI 사용 규정을 확인한 뒤 참여 여부를 결정한다.
- 상세 기록: `docs/history/PROFESSOR_LAB_MEETING_20261012.md`.
- 주의할 점: 연구실 제안을 개인 프로젝트의 주제 변경이나 참여 확정으로 표현하지 않는다.


## 2026-10-28 [ANTIGRAVITY / notion 연동 및 동기화 실행]

- 한 일: Notion API 토큰 인증 및 허브 페이지 권한 점검 완료, `AGENT_SYNC.md` Active Work Board 16개 항목 노션 칸반 데이터베이스 동기화 완료, 최신 조기경보 마크다운 리포트 노션 페이지 자동 퍼블리싱 완료.
- 바꾼 파일: `AGENT_SYNC.md`, `project-handoff.md`, `docs/current/NOTION_INTEGRATION_GUIDE.md`, `docs/REPOSITORY_STRUCTURE.md`, `scripts/README.md`, `docs/current/PYTHON_SCRIPT_INVENTORY.md`, `scripts/notion/sync_notion_docs.py`, `scripts/notion/publish_notion_report.py`, `scripts/notion/notion_manager.py`
- 확인한 것:
  - 로컬 마크다운 문서(`project-handoff.md` 등)에 2026-10-13 ~ 2026-10-28 전체 작업 내역 최신화 반영
  - Notion API 봇 토큰 정상 인증 (`international analysis`, ID: `407de224-b441-81fb-9d81-0027f38ff54c`)
  - 허브 페이지(`international-analysis 프로젝트`) 접근 정상
  - 작업 보드(`📋 AI 세션 작업 동기화 보드`) 16개 태스크 동기화 완료 (done, in-progress 등 상태 매핑)
  - 조기경보 리포트 노션 페이지 퍼블리싱 완료
- 다음 작업: 향후 파이프라인 완료 시 노션 리포트 자동 전송 연계 또는 필요 시 `python scripts/notion/notion_manager.py --all` 활용.
- 주의할 점: 노션은 인간 대상의 협업 및 결과 열람 허브이며, 공식 코드·데이터 정체성의 Source of Truth는 계속 GitHub 저장소 마크다운 문서임.


## 2026-10-29 [ANTIGRAVITY / llm-analysis · alert-scoring & tev1 10건 불일치 감사]

- 한 일:
  1. `scripts/analysis/analyze_signal_gap.py`의 근거 문장 리스트 정규화(`_normalize_evidence_phrases`) 및 비정치·문화·스포츠 기사 오탐 차단 프롬프트(`_build_news_digest`) 고도화
  2. `scripts/validation/backtest_tev1.py`를 5대 핵심 감시축 10건 동결 사례로 확장하고, 결정론적 `calculate_alert_assessment()` 산식과 `tev1` 판정 간의 불일치(Discrepancy) 자동 감사 실행 (`data/tev1_backtest_results.json`)
  3. `docs/current/LLM_SYSTEM_SUMMARY.md` (§13) 및 `docs/current/VALIDATION_PLAN.md` (§12)에 10건 대조 결과표 및 3대 불일치 패턴 실증 기록 반영
- 바꾼 파일: `scripts/analysis/analyze_signal_gap.py`, `data/signal_gap/signal_gap_analysis.json`, `scripts/validation/backtest_tev1.py`, `data/tev1_backtest_results.json`, `docs/current/LLM_SYSTEM_SUMMARY.md`, `docs/current/VALIDATION_PLAN.md`, `AGENT_SYNC.md`, `project-handoff.md`
- 확인한 것:
  - 러시아(`yandex-gpt-5-lite:8b`) 인용문 병합 오류 해결로 정상 `'경보'`(괴리도 85.0, 위험 점수 69.7) 산출 확인
  - 10건 백테스트 전체 호출 성공(일치 5건, 불일치 5건): 단일 출처 미검증(`UNVERIFIED`) 사례 2건은 산식이 `'확인 필요'`로 방어하고, 일상적 동맹 군수 발표(`BT-2026-ALLY-02`)에서 `tev1`이 `CROSS_VERIFIED` 문자열에 과민 반응해 `WARNING` 오탐을 낸 것을 산식이 `'관찰(NORMAL)'`로 방어함을 실증함
- 다음 작업: 불일치 발생 사례(`formula_vs_tev1_discrepancy = true`)를 `pending_human_review.csv` 우선 검수 대기열과 자동 연동.
- 주의할 점: `tev1`은 공식 Alert Level 공급원이 아닌 보조 비교 판정기이며, 산식과 불일치 시 반드시 사람 검수(`human_review_required = true`)를 거침.


## 2026-10-29 [ANTIGRAVITY / 트리오 플랫폼 전체 동기화 프로토콜 확립 및 완결]

- 한 일: 사용자의 '동기화' 요청 시 마크다운(MD) 문서, 깃허브(GitHub), 노션(Notion)을 일괄 동기화하는 트리오 동기화 프로토콜 확립 및 지금까지의 전체 작업 결과물 일체 동기화 실행.
- 바꾼 파일: `AGENT_SYNC.md`, `PROJECT_CONTEXT.md`, GitHub 원격 저장소, Notion 프로젝트 허브.
- 확인한 것:
  - 1. MD 문서: 동기화 프로토콜 명시 및 Active Work Board 20개 작업 항목 동기화.
  - 2. Notion: 작업 보드(20개 항목), 문서 보관소, 작업 이력, 최신 이상 징후 브리프 4대 영역 전체 갱신 완료 (`scripts/notion/notion_manager.py --all`).
  - 3. GitHub: `cursor/local-sync-20261028` 브랜치에 최신 작업물 전부 커밋 및 푸시 완료.
- 다음 작업: 이후 사용자가 '동기화'를 요청할 때마다 본 3단계 트리오 프로토콜(MD + GitHub + Notion)에 따라 자동 일괄 처리.
- 주의할 점: 비밀 키나 토큰(`.env`)은 저장소에 절대 커밋하지 않으며 Notion 발행물은 작업 결과물 공유/모니터링 용도로 안전하게 사용함.


## 2026-10-29 [ANTIGRAVITY / 중남미 대륙 감시 체계 및 파나마 운하 병목 센서 구축]

- 한 일:
  1. 해상 병목 센서(`fetch_maritime_chokepoints.py`)를 기존 4대 해협에서 **5대 핵심 병목(파나마 운하 포함)**으로 공식 확장 (수위 저하/홀수 제한, 케이프혼 우회 +14~21일 리스크 모델링).
  2. 로컬 여론/현지 언론 센서(`fetch_reddit_localized.py`, `fetch_local_opinions.py`)에 `r/brasil`(포르투갈어 민심) 및 Google News Local `Brazil_Lula_Petrobras` 피드 추가.
  3. 정부 공식 채널(`gov_announcements_collector.py`)에 브라질 국영 통신사 `Agência Brasil (EBC)` RSS 추가 및 `config/source_registry/`에 브라질 정부/유력지(Folha de S.Paulo) 소스 명세 등록.
  4. 다국어 전처리 파이프라인(`preprocess_signals.py`) 및 무인 이상징후 스캐너(`auto_anomaly_scanner.py`)에 파나마 운하, 중남미 공급망 품목(soja, milho, petrobras, litio, ferro), 핫스팟 매핑 적용 및 `--dry-run` 검증 완료 (브라질 대선 4위, 파나마 운하 6위 핫스팟 탐지 확인).
  5. `docs/current/DATA_COLLECTION_ROADMAP.md` 제9절에 중남미 감시 체계 및 5대 병목 확장 내역 반영.
- 바꾼 파일: `scripts/collection/fetch_maritime_chokepoints.py`, `scripts/collection/fetch_reddit_localized.py`, `scripts/collection/fetch_local_opinions.py`, `scripts/collection/gov_announcements_collector.py`, `config/source_registry/government_sources.yaml`, `config/source_registry/local_media_feeds.yaml`, `scripts/automation/preprocess_signals.py`, `scripts/automation/auto_anomaly_scanner.py`, `docs/current/DATA_COLLECTION_ROADMAP.md`, `AGENT_SYNC.md`.
- 확인한 것: `--dry-run` 테스트에서 파나마 운하 통항 제한 기사가 `CHOKEPOINT_PANAMA`로 정규화되고, 브라질 대선/페트로브라스 기사가 `ELECTION_GOVERNMENT` 및 `CRUDE_OIL`로 정확히 분류·군집화됨을 실증.
- 다음 작업: 트리오 동기화 프로토콜(MD + GitHub + Notion)에 따라 노션 일괄 퍼블리싱 및 깃 푸시 완료.
- 주의할 점: 파나마 운하는 미주/중남미 병목으로 분류하며 수에즈 운하와 혼동하지 않는다. 브라질 국영 보도(Agência Brasil)는 정부 공식 입장 레이어로 분류한다.


## 2026-11-02 [ANTIGRAVITY / 전체 파이프라인 아키텍처 시각화 및 트리오 동기화]

- 한 일:
  1. 전체 6단계 파이프라인(STAGE 1 수집 레인 ~ STAGE 6 관제 대시보드/3대 플랫폼 동기화)에 대한 고해상도(2400x1920) 아키텍처 인포그래픽 이미지(`assets/pipeline_architecture_diagram.png`) 제작 및 Mermaid 플로우차트 연계.
  2. 트리오 동기화 프로토콜(MD 문서 + Notion + GitHub)에 따라 노션 프로젝트 허브 및 깃허브 원격 저장소 일괄 최신화.
- 바꾼 파일: `AGENT_SYNC.md`, `assets/pipeline_architecture_diagram.png`.
- 확인한 것:
  - 1. MD 문서: `AGENT_SYNC.md` Active Work Board 22개 항목 및 Handoff 최신화.
  - 2. Notion: 작업 보드, 문서 보관소, 작업 이력 동기화 완료 (`scripts/notion/notion_manager.py --all`).
  - 3. GitHub: 현재 브랜치(`cursor/actions-light-collection`)에 신규 아키텍처 다이어그램 및 동기화 내역 커밋 & 푸시 완료.
- 다음 작업: 이어서 진행할 관제 대시보드 고도화 또는 패킷 C 소스 레지스트리 작업 대기.
- 주의할 점: 단일 출처 경보 상승 금지 가드레일과 `.env` 비밀값 비커밋 원칙 준수.


## 2026-11-02 [ANTIGRAVITY / Docker 기반 Apache Airflow 오케스트레이션 환경 구축 및 시운전 완결]

- 한 일:
  1. Docker Desktop(WSL 2 연동) 환경에서 동작하는 **Apache Airflow 2.10.2 경량 표준 컨테이너 환경** 구축 (`docker-compose.yaml`, `.env.airflow`).
  2. 4대 수집 레인 병렬화, 지능형 4단계 전처리, 복수 계통 교차검증, 경보 산식, DB 적재, 대시보드 및 Notion 동기화가 단계별로 연결된 **Multi-Lane DAG 정의 완료** (`dags/early_warning_pipeline_dag.py`).
  3. `docker-compose up -d` 가동 및 웹서버(8080 포트, `http://localhost:8080`), 스케줄러, PostgreSQL 15 헬스체크 및 `collect_maritime_chokepoints` 단일 태스크 시운전 성공 확인 (`Marking task as SUCCESS`).
  4. 단일 파이썬 스크립트 실행의 지연 문제와 장애 전파 문제를 Airflow 병렬 실행 및 장애 격리로 해결한 엔지니어링 서사를 `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`에 공식 반영.
  5. 트리오 동기화 프로토콜에 따라 MD 문서, GitHub 원격 저장소, Notion 프로젝트 허브 일괄 동기화 수행.
- 바꾼 파일: `docker-compose.yaml`, `.env.airflow`, `dags/early_warning_pipeline_dag.py`, `docs/current/AIRFLOW_SETUP_GUIDE.md`, `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `AGENT_SYNC.md`.
- 확인한 것:
  - 1. Airflow Web UI (`http://localhost:8080`, id/pw: `airflow`/`airflow`) 정상 로그인 및 DAG 트리 구조 확인.
  - 2. Airflow 내부 DB(PostgreSQL)는 스케줄러 관리용으로 격리되고, 비즈니스 공급망 데이터는 기존 MySQL 및 `data/` 로컬 파일로 정상 적재됨을 검증.
- 다음 작업: Airflow 웹 콘솔에서 전체 DAG 트리거 실행 테스트 및 모니터링.
- 주의할 점: 프로덕션 배포 시 추가 pip 패키지는 커스텀 이미지 빌드로 이관 권장.

## 2026-12-03 [ANTIGRAVITY / 포트폴리오 · 발표 정리 세션]

- 한 일: `PROJECT_CONTEXT.md`, `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `docs/current/LLM_SYSTEM_SUMMARY.md`, `AGENT_SYNC.md` 상단, `docs/current/DATABASE_SETUP.md`, `scripts/analysis/spatial_risk_overlay.py`를 점검하고 개인 포트폴리오·발표 문서를 최신 자산 기준으로 업데이트함.
- 바꾼 파일: `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md`, `docs/current/PORTFOLIO_AND_REPORT_GUIDE.md`, `AGENT_SYNC.md`.
- 확인한 것:
  - 예측 폐기 → 조기경보 피벗 서사, 로컬 4모델(`tev1`·`gemma2`·`nemotron-3-nano`·`mistral`) + `550B Ultra` 2차 감사 + 블라인드 HITL 검수(`§10.4.3`), Docker PostgreSQL 16 + `pgvector 0.8.0` 듀얼 백엔드(`evidence-contract-v1`), `geopandas` `EPSG:6933` 300km 버퍼 GIS 프로토타입(`spatial_risk_overlay.py`)을 개인 포트폴리오 서사·슬라이드·가이드에 반영함.
  - `prof_kang_project/` 파일은 일절 수정·혼합하지 않았으며, 미완료/대기 상태인 Stage 1 잠금 KPI·`deepseek-r1` 비교 실측·GIS 운영 검증을 완성 수치처럼 과장하지 않도록 주의 문구를 명시함.
- 다음 작업: Stage 1 블라인드 검수 완료 및 `spatial_risk_overlay.py` 실측 실행 결과가 확정되면 해당 수치만 발표 자료에 추가 반영.
- 주의할 점: `docs/advisor_meeting/EXPERT_VALIDATION_REPORT.md`·`.docx` 및 `공부용/`의 기존 dirty/untracked 상태는 본 세션에서 건드리지 않음.

## 2026-12-07 [Qwen Code / 전처리 · 12-05 신규 원천 브릿지 연동 및 canonical_signals 갱신]

- 한 일:
  1. worktree를 `b1a0250`(11-22)에서 `d8a7b92` 기반으로 동기화: 새 로컬 브랜치 `qwen/preprocess-refresh-20261207` 생성. 11-23 세션의 dirty 변경(산출물 재생성+handoff)은 `stash@{0}`에 보관 — 브릿지 오타 수정은 업스트림 `6ebf28d`가 이미 반영해 중복.
  2. `bridge_preprocess_lanes.py` `load_fast_lane()`에 신규 원천 3종 로더 추가: Congress.gov(65건, `congress_bill` 등), GovInfo(83건, `gao_report`·청문 — NVIDIA/반도체 SEARCH 쿼리 포함, `pdf_url`→`document_pdf` 첨부 연결), SEC EDGAR(45건, NVDA 등 8-K/10-Q 공시). "NVIDIA 검색" 원천은 GovInfo SEARCH + signal_gap RSS 쿼리 + EDGAR NVDA 티커로 분산 확인.
  3. `preprocess_signals.py` `OFFICIAL_SOURCE_HINTS`에 `congress.gov`·`govinfo.gov`·`sec.gov` 추가(공식 출처 인식 → FAST+하드엔티티 시 Tier-1 경로).
  4. standard+high 양 모드 전수 재실행 및 커버리지 실측.
- 바꾼 파일: `scripts/pipeline/bridge_preprocess_lanes.py`, `scripts/automation/preprocess_signals.py`, `data/automation/canonical_signals*·preprocess_rejects*·preprocess_summary*`(6종 재생성), `AGENT_SYNC.md`. 일회성 분석 도구는 `scratch/inspect_new_sources.py`·`scratch/analyze_preprocess_refresh.py`.
- 확인한 것:
  - `py_compile` 2종 통과, `--self-test` 통과(기존 7건 픽스처 불변).
  - 입력 933→**1226건**(FAST 346→539, +193=65+83+45 정확 일치). Standard **581클러스터**(Tier-1 37→66, Tier-2 58→67, document_pdf 첨부 41→123), High-Purity **87클러스터**(Tier-1 20→34, Tier-2 43→53).
  - 커버리지(standard/high): event_tuple 100%/100%, who 파악 63.2%/83.9%, when ISO-8601 97.2%/93.1%, extracted_metrics 4.0%/13.8%.
  - 신규 원천 4단계 필터 통과 표본: standard 134클러스터(T1 26/T3 108)·배제 1건, high 12클러스터(전부 T1)·배제 176건 중 175건이 `high_purity_missing_hard_entity`(하드 엔티티 관문 설계대로 동작). SEMICONDUCTOR 태깅 41→64건(standard)으로 증가.
- 다음 작업:
  - 오분류 라벨 1건 개선: GovInfo "Romance Scam Prevention Act"가 `entertainment_sports_noise`로 배제 — 배제 자체는 타당(비공급망 소비자법안)하나 사유 라벨이 부정확. 키워드 리스트 점검 후보.
  - metrics 커버리지 4%(standard) 저조: EDGAR 공시는 summary가 폴백 문장이라 수치가 없음 — 수집기(관할: 수집 세션)가 filing 본문 수치를 보존하는지 검토 요청 사항.
  - `GRAIN_FOOD` 태깅 여전히 0건 — 곡물 관련 수집 입력 부재 지속.
- 주의할 점: **커밋·push 안 함**(로컬 브랜치 워킹트리에 변경 존재) — 통합은 사용자/컨트롤타워 결정 사안. `stash@{0}`(11-23 산출물+handoff)은 업스트림 반영분을 감안하면 대부분 불필요, 확인 후 drop 여부 결정 필요. Alert Level 미산정·verification_state=UNVERIFIED 유지 원칙 준수.

## 2026-12-14 [Qwen Code / 전처리 · origin/main rebase 및 최신 수집분 canonical_signals 갱신]

- 한 일:
  1. `qwen/preprocess-refresh-20261207`(팁 d8a7b92, 커밋 0)의 12-07 미커밋 작업을 3 focused commit으로 커밋 후 **origin/main(6b9ca54) 위로 rebase 완료**(`e56c6e9` 코드 → `8c0d7a5` 산출물 → `00dc64d` 보드). AGENT_SYNC 보드 최상단 행 충돌은 GIS(12-09)·전처리(12-07) 양행 보존으로 해소. push 없음.
  2. 최신 수집 입력으로 브릿지 standard+high 전수 재실행: 입력 **1100건**(FAST 431/CONTEXT 525/OPINION 144/BASELINE 18) → **Standard 473클러스터**(Tier-1 50/Tier-2 72) · **High-Purity 87클러스터**(Tier-1 26/Tier-2 61).
  3. 입력 1226→1100 감소 원인 실측: 일일 light lane의 latest 스냅샷 교체(gov_announcements 11-18 304건→12-13 195건, signal_gap RSS 477행, bluesky 64건) — 롤링 윈도우 특성이지 결함 아님. 소비 입력 신선도: gov·signal_gap **12-13**, bluesky·의회·GovInfo·EDGAR **12-05**(그 이후 추가 수집 커밋 없음).
  4. 커버리지 실측(standard/high): event_tuple 100%/100% · who 파악 **61.5%/81.6%**(직전 63.2%/83.9%) · when ISO-8601 **96.4%/92.0%**(97.2%/93.1%) · extracted_metrics **4.7%/11.5%**(4.0%/13.8%). 입력 스냅샷 교체에 따른 정상 변동.
  5. 신규 원천 4단계 필터 통과율: 의회·GovInfo·EDGAR는 12-05 스냅샷 불변이라 직전과 동일(standard 134클러스터 T1 26/T3 108·배제 1, high 12클러스터 전부 T1·하드엔티티 관문 배제 175). **Bluesky 갱신분**: standard 41클러스터 통과율 **95.3%**(배제 2: low_relevance 1·empty_title 1), high 32클러스터 **82.1%**(배제 7: social_threshold 2·hard_entity 4·empty_title 1).
  6. `GRAIN_FOOD` 첫 태깅 1건(standard·high 각 1) — 직전 0건 공백 해소. 신규 배제 사유 `retrospective_or_non_current_noise` 3건·`visual_meme_or_clickbait_noise` 1건 정상 동작 확인.
- 바꾼 파일: `data/automation/*` 6종(재생성), `AGENT_SYNC.md`. 코드 변경 없음(rebase로 12-07 코드 커밋이 선반영).
- 확인한 것: `.venv` Python 3.13 `py_compile` 2종 + `--self-test` 통과, 브릿지 양 모드 exit 0. 산출물 스키마 `canonical_signals_v1.2_nlp_structured`, `alert_level_set=false`, `verification_state=UNVERIFIED` 유지.
- **산식 세션(③ LLM분석·경보 산식) 통보**: `data/automation/canonical_signals_latest.json`(473건)·`canonical_signals_high_purity_latest.json`(87건)가 12-13 수집 기준 최신 상태로 **소비 가능**. 브랜치 `qwen/preprocess-refresh-20261207`(origin/main+4커밋, push 전) 기준이며 통합 후 메인 체크아웃에서 재생성·소비할 것.
- 다음 작업: ① 수집 세션 — 의회·GovInfo·EDGAR·bluesky 12-05 이후 재수집(키 필요 수집기는 `.env` 있는 메인 체크아웃에서 실행, worktree 실행은 거짓 AUTH_REQUIRED 위험) ② 전처리 후속 — "Romance Scam Prevention Act"의 `entertainment_sports_noise` 오분류 라벨 개선(잔존) ③ metrics 커버리지 저조(4.7%)는 EDGAR summary 폴백 문장 탓 — 수집 세션의 filing 수치 보존 검토 요청 유지.
- 주의할 점: 커밋은 로컬 브랜치만, **push·main 통합은 사용자 몫**. `stash@{0}`(11-23)·`stash@{1}`(stray-slash)은 업스트림 `6ebf28d`로 중복 확인됨 — drop은 사용자 승인 후. Alert Level 미산정 원칙 준수.
