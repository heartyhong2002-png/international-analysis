# STATUS.md — 세션별 현재 상태 단일 진입점

> ## 필수 운영 규칙 (모든 세션 공통)
> 1. **작업 시작 전 반드시 먼저 읽는다**: `git fetch origin`으로 최신 기준선(`origin/main`)을 확인한 뒤 이 파일(`STATUS.md`)에서 본인 영역과 연관 세션의 **현재 상태 · 다음 할 일 · 블로커**를 확인한다.
> 2. **작업 종료 시 자기 담당 영역만 갱신한다**: 작업이 끝나면 **본인 섹션**의 `현재 상태`, `최근 완료`, `다음 할 일`, `마지막 업데이트`만 짧고 사실대로 갱신한다. 다른 세션의 섹션은 무단 수정하지 않는다.
> 3. **충돌 방지**:
>    - 전용 브랜치 격리(`antigravity/*`, `kimi/*`) 및 파일 소유권 분리(`AGENTS.md` §4)를 지킨다.
>    - `STATUS.md`에는 **현재 스냅샷(요약 3~5줄)**만 두고, 긴 작업 로그·핸드오프·커밋 이력은 `AGENT_SYNC.md`에 남긴다.
> 4. **`AGENT_SYNC.md`와의 역할 분리**:
>    - **`STATUS.md` (이 파일)**: 세션 간 빠른 연동용 **현재 상태 대시보드** (덮어쓰기 스냅샷)
>    - **`AGENT_SYNC.md`**: **Active Work Board · 작업 이력/핸드오프 원장(append-only) · Git 동기화 프로토콜(§A/§B)**
> 5. **진실의 원천**: 대화 기억이 아니라 **`git tip` (`origin/main`)**과 실제 파일/실측 로그를 기준으로 기록한다. 미완료·분모 0(`N=0`) 항목을 성과처럼 쓰지 않는다.

- **기준일**: `2026-12-28`
- **기준 브랜치/커밋**: `main` / `541ee91` (`origin/main` 기준, 로컬은 pull 전)

---

## 한눈에 보기 (세션 요약)

| # | 세션 | 담당 주체/경로 | 현재 상태 | 마지막 업데이트 |
| :-: | :--- | :--- | :--- | :-: |
| 1 | 컨트롤타워 | 조율 · `docs/SESSION_PROMPTS.md` | `활성` | 2026-12-28 |
| 2 | 데이터 수집 파이프라인 | Kimi Code · `scripts/collection/*`, `config/source_registry/*` | `주의(Actions #105 push 충돌)` | 2026-12-28 |
| 3 | 데이터 필터링 및 전처리 | Kimi Code · `scripts/automation/preprocess_signals.py`, `data/automation/*` | `완료(정기 배치)` | 2026-12-26 |
| 4 | 데이터베이스 | Kimi Code · `scripts/db/*`, Docker PG16 / Supabase PG17 | `점검 대기` | 2026-12-21 |
| 5 | LLM 분석·경보 산식 | `scripts/analysis/*`, `scripts/validation/run_multi_judge_audit.py` | `갱신 완료` | 2026-12-26 |
| 6 | GIS·공간 리스크 | Antigravity · `scripts/analysis/spatial_risk_overlay.py`, `config/spatial/*` | `완료(유지보수)` | 2026-12-21 |
| 7 | 대시보드·보고서 | Antigravity · `scripts/dashboard/*`, `output/dashboard/*` | `유지보수` | 2026-12-17 |
| 8 | 검증·품질관리 QA | Kimi Code · `scripts/validation/*`, `data/validation*.csv` | `병목(Stage 1 0/7)` | 2026-12-26 |
| 9 | 발표·포트폴리오 문서화 | `docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md` | `완료(보완 가능)` | 2026-12-17 |
| 10 | Hermes 설계 | `docs/current/AI_AGENT_SESSION_PROMPT.md`, S20 Ultra Hermes | `점검 필요` | 2026-12-26 |
| 11 | 강송희 교수님 피드백 | `prof_kang_project/*` (포트폴리오와 분리 유지) | `진행 중` | 2026-12-10 |

---

## 1. 컨트롤타워
- **현재 상태**: `활성` — 노트북 미가동(Always-On) 클라우드 배치(`daily_ews_batch.yml`) 첫 자동 반영 성공(`4ce5ac5`, `2026-12-28 02:22 UTC`), `daily_pipeline.yml` #105 push 경합 원인 확인 완료
- **최근 완료**:
  - `AGENTS.md` §4 Antigravity ↔ Kimi Code 병행 연동 규칙 커밋·푸시(`e9f0a38`)
  - 클라우드 1단계(`.github/workflows/daily_ews_batch.yml`, `scripts/automation/record_daily_ews_metrics.py`) 및 세션별 인수인계서 반영·푸시(`fcab66a`, `999c46f`)
  - `Daily Geopolitics Data Collection` #105 (`52206012668`) 실패 원인 확인(S20 Ultra `19d2179`와 non-fast-forward `git push` 충돌) 및 `STATUS.md` 기록(2026-12-28)
- **다음 할 일**:
  - `.github/workflows/daily_pipeline.yml`에 `git pull --rebase origin main`(또는 재시도 루프) 및 `concurrency` 가드 추가 검토·승인
  - 2단계(Supabase PG17 자동 적재)·3단계(GitHub Pages 배포) 착수 순서 조율

## 2. 데이터 수집 파이프라인
- **현재 상태**: `주의 (Actions #105 push 충돌)` — S20 Ultra 24/7 매시간 푸시(`318076a`·`541ee91`)는 정상, 수집 단계 자체는 전 항목 성공
- **최근 완료**:
  - 중국·홍콩·대만 신규 공개 RSS 18종 등록·검증(총 88/88 SUCCESS, 873건, `dc5eb5f`~`f935554`)
  - GovInfo/EDGAR XBRL/Congress.gov/Bluesky 재수집 및 `--limit`/`--dry-run` 추가(2026-12-17)
  - 2026-12-28 11:02 KST #105 실패 원인 특정: 수집 4종 모두 성공했으나 `01:59:19 UTC` S20 Ultra 푸시(`19d2179`) 직후 `02:01:42 UTC`에 `git pull --rebase` 없는 `git push`가 `! [rejected] main -> main (fetch first)` (`exit code 1`)로 거절됨(`b249204` 미반영)
- **다음 할 일**:
  - `.github/workflows/daily_pipeline.yml`의 `Commit collected artifacts` 단계에 `git pull --rebase origin main` (+ 충돌/경합 대비 push 재시도) 추가
  - 수정 후 `workflow_dispatch` 수동 1회 재실행으로 녹색 완료 확인 (Node.js 20 deprecation 경고는 추후 `actions/checkout@v5`·`setup-python@v6` 검토)

## 3. 데이터 필터링 및 전처리
- **현재 상태**: `완료(정기 배치)` — MinHash LSH 후보 인덱싱 및 규칙 확장 `main` 반영 완료
- **최근 완료**:
  - `61e109d`: 전처리 규칙 확장, 선택 NLP 라이브러리 연동, MinHash LSH 후보 인덱싱 연결 완료
  - Romance Scam 입법 명칭 오분류 가드 수정 및 Standard/High-Purity 재생성(2026-12-19)
- **다음 할 일**:
  - `daily_ews_batch.yml`(ubuntu-latest + `requirements.txt`) 환경에서 `bridge_preprocess_lanes.py` 완주 확인
  - 클라우드 자동 커밋(`data/automation/*`)과 로컬 작업 충돌 방지를 위해 작업 전 `git pull` 습관화

## 4. 데이터베이스
- **현재 상태**: `점검 대기` — Docker PG16(`intl_postgres`) + MySQL 폴백 듀얼 백엔드(`evidence-contract-v1`) 및 Supabase PG17 백업 완료
- **최근 완료**:
  - MySQL→Docker PG16(`39테이블·15,869건`) 이관 및 Supabase `intl_analysis` 스키마(`39테이블·15,869건·14뷰`) 백업·검증 완료(2026-12-21)
  - 검증 CSV 실적재(각 28건 INSERT, 멱등 확인) 및 `DATABASE_SETUP.md` §3.4 MCP 전환 검토안 작성(2026-12-17)
- **다음 할 일**:
  - `TEST fixture` cleanup `--execute` 사용자 승인 여부 결정
  - Always-On **2단계**: GitHub Secrets(`SUPABASE_DB_URL`) 기반 일일 스냅샷 Supabase 직접 적재 설계
  - `outcome_followup`(T+7/T+30 후속 추적) 저장 형식 확정(테이블 vs CSV)

## 5. LLM 분석·경보 산식
- **현재 상태**: `갱신 완료` — `early-warning-v2` 기준 `signal_gap_analysis.json` 최신화 완료
- **최근 완료**:
  - `bcff296`: `signal_gap_analysis.json`을 `early-warning-v2`로 재분석 갱신(2026-12-26)
  - 4모델(`tev1:latest`, `gemma2:9b`, `nemotron-3-nano:4b`, `mistral:7b`) + `--nim-escalate` 재감사 7/7 오류 0건 및 `rule_vs_judge_kpi` 실측(2026-12-10, `f23ba20`)
- **다음 할 일**:
  - 갱신된 `early-warning-v2` `signal_gap_analysis.json` 기준으로 `record_daily_ews_metrics.py` 분모·보류율 재확인
  - 로컬 Ollama 감사는 노트북 가동 시 주 1~2회 배치 원칙 유지

## 6. GIS·공간 리스크
- **현재 상태**: `완료(유지보수)` — `EPSG:6933` 300km 버퍼 + `where_granular` 세부 좌표 반영 완료
- **최근 완료**:
  - `where_granular` 세부 좌표 소비 및 공간 스냅샷 갱신(`8187f5a`)
  - 워싱턴 D.C./애리조나 팹·브뤼셀/벨트호벤 분리 및 `macro_region_centroid` 가드레일 적용(2026-12-09)
- **다음 할 일**:
  - 신규 수집 지역/공급망 자산 추가 시 `config/spatial/supply_chain_assets.geojson` 확장
  - `공부용/study_geopandas.ipynb`는 개인 학습용이므로 배포/커밋과 분리 유지

## 7. 대시보드·보고서
- **현재 상태**: `유지보수` — 정적 HTML(Leaflet) · Streamlit(PyDeck) 통합 프로토타입 가동 가능
- **최근 완료**:
  - "사람 검수 일치율 66.7%" 문구를 "톤 분류 표본 검수 일치율 (4/6, 2026-09 tone_review_log, N=6)"으로 정정하고 PG backend 재생성(2026-12-17)
  - `EXPERT_VALIDATION_REPORT` MD/DOCX 재생성(2026-12-10)
- **다음 할 일**:
  - Always-On **3단계**: `daily_ews_metrics_log.csv` 시계열 패널 추가(`pending` 명시) 및 GitHub Pages 자동 배포 검토
  - `early-warning-v2` 갱신분 반영 HTML 재생성 여부 확인

## 8. 검증·품질관리 QA
- **현재 상태**: `병목 (Stage 1 사람 블라인드 검수 0/7)` — 분모 0은 `측정 대기 (N=0)` 원칙 적용 중
- **최근 완료**:
  - `pending_blind_review_stage1.csv` 최신 추출(2026-12-24, 7건, 모델 출력 마스킹)
  - T9/T10 트리거 구현 및 `PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md` 설계안 작성(2026-12-17)
  - 일별 분모 기록기 `record_daily_ews_metrics.py` 드라이런으로 `pending 4/7 (57.1%)` 경보 피로도 플래그(`WARNING_HIGH_PENDING_RATIO`) 확인(2026-12-26)
- **다음 할 일**:
  - **최우선**: Stage 1 사람 블라인드 검수 7/7 잠금(`human_blind_review.py --interactive`)
  - `alert_fatigue_flag == WARNING_HIGH_PENDING_RATIO` 발생 건 `data/false_alarm_missed_signal_log.csv` append-only 기록
  - `T9/T10` 표 행 작성안 `VALIDATION_PLAN.md` 본문 반영 승인 확인

## 9. 발표·포트폴리오 문서화
- **현재 상태**: `완료(보완 가능)` — `PRESENTATION_PORTFOLIO_NARRATIVE.md` 2026-12-17 기준 최신화
- **최근 완료**:
  - `bc305ab`: 2026-12-17 사실 기준 최신화, T9/T10·톤검수 정정 반영, 신뢰도 면접 Q&A 추가
- **다음 할 일**:
  - 노트북 미가동 Always-On 아키텍처(S20 Ultra + GitHub Actions + Supabase + Hermes Discord) 및 `bcff296` 반영 여부 보강
  - Stage 1 잠금 전 성능 주장·과장 표현 금지 유지 (`prof_kang_project/`와 분리)

## 10. Hermes 설계
- **현재 상태**: `점검 필요` — S20 Ultra Hermes 24/7 가동 중, GitHub Actions Discord Webhook 연결 대기
- **최근 완료**:
  - S20 Ultra(Termux Ubuntu 26.04) 24/7 이관 및 매시간 수집 푸시 정상 동작 확인
  - PC Hermes/Discord 게이트웨이 중복 실행 0건 점검(2026-12-17)
- **다음 할 일**:
  - GitHub Secrets에 `DISCORD_WEBHOOK_URL` 등록(일일 07:30 KST EWS 요약 수신 연동)
  - `docs/current/AI_AGENT_SESSION_PROMPT.md`(11-13 기준)를 S20 Ultra Hermes + `daily_ews_batch.yml` 기준으로 최신화
  - PC Tailscale 재로그인 및 `gateway_state.json` stale PID 정리 확인

## 11. 강송희 교수님 피드백
- **현재 상태**: `진행 중` — `prof_kang_project/` 전용 트랙 (개인 포트폴리오와 분리 유지)
- **최근 완료**:
  - BofA 비평 피드백 정리(`prof_kang_project/feedbacks/20261210_bofa_early_warning_feedback.md`) 및 `README.md` Action Item #3 등록
  - 컨트롤타워 인수인계서(`docs/handoff/PROF_KANG_DIRECTION_REASSESSMENT_HANDOFF_20261210.md`) 작성
- **다음 할 일**:
  - Precision · Base Rate · Alert Rate 분모 검증 원칙 및 Always-On 자동 누적 파이프라인 설계를 학술 보고서/논문 방법론 초안에 반영 *(실측 KPI는 Stage 1 잠금 전 기재 금지)*
  - `prof_kang_project/reports/` untracked 산출물 정리 여부 확인
