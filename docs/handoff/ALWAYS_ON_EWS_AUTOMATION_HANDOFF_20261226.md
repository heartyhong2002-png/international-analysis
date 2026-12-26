# 노트북 미가동(Always-On) 조기경보 자동화 전환 — 세션별 인수인계

- **작성일**: 2026-12-26
- **작성자**: ANTIGRAVITY
- **기준 문서**:
  - `PROJECT_CONTEXT.md` (정체성: 예측 금지, OSINT 리스크 조기경보)
  - `AGENTS.md` §4 (Antigravity ↔ Kimi Code 소유권 분리 · 브랜치 격리 · 상호 열람)
  - `docs/SESSION_PROMPTS.md` (세션 1~10 역할 경계)
  - `docs/advisor_meeting/PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md` (분모 0 = `측정 대기 (N=0)`, `pending` 분리 계상, 경보 피로도 50% 가드레일)
  - `.github/workflows/daily_pipeline.yml` (기존 07:00 KST light 수집)

---

## 1. 이번에 구현한 1단계 (클라우드 상시 배치 기반)

노트북 전원과 무관하게 24/7 동작하는 **Layer 1~3**의 1단계 골격을 추가했습니다.

| 파일 | 역할 | 비고 |
| --- | --- | --- |
| `.github/workflows/daily_ews_batch.yml` | 매일 07:30 KST(22:30 UTC) GitHub Actions에서 `bridge_preprocess_lanes.py` (standard / high) + 일별 분모 지표 기록 + 선택 Discord 알림 + 자동 커밋 | `daily_pipeline.yml`(07:00 KST) 직후 실행, Ollama 불필요 |
| `scripts/automation/record_daily_ews_metrics.py` | append-only `data/validation/daily_ews_metrics_log.csv` 기록기 + 선택 `DISCORD_WEBHOOK_URL` 알림 | stdlib 전용, 날짜 중복 방지(`--force`로 재기록 가능), `N=0` → `측정 대기 (N=0)` 가드레일 내장 |

> **중요**: Kimi Code 전담 파일(`scripts/automation/preprocess_signals.py`, `data/automation/*`, `scripts/db/*`)과 개인/교수님 폴더(`prof_kang_project/`, `공부용/`)는 수정하지 않았습니다.

---

## 2. 세션별 인수인계 (내 MD 파일 기준)

### 세션 1 · Control Tower (`docs/SESSION_PROMPTS.md` §1)
- **해야 할 일**:
  - `.github/workflows/daily_ews_batch.yml` 수동 1회(`workflow_dispatch`) 실행 결과를 점검하고, S20 Ultra 엣지 푸시와 `git pull --rebase origin main` 충돌이 없는지 확인.
  - 1단계 안정화 후 2단계(Supabase 적재)·3단계(GitHub Pages 배포) 착수 순서 조율.
- **완료 기준**: Actions 녹색 완료 + `data/validation/daily_ews_metrics_log.csv` 첫 행 생성 확인.

### 세션 2 · Data Collection / 세션 2-1 · Preprocessing (Kimi Code 전담, `docs/SESSION_PROMPTS.md` §2·§2-1)
- **참고 문서**: `docs/current/DATA_COLLECTION_GUIDE.md`, `docs/current/PREPROCESSING_SESSION_PROMPT.md`
- **해야 할 일**:
  - 로컬 워킹트리에 남아 있는 `scripts/automation/preprocess_signals.py` 및 `data/automation/*` 6종 미커밋 변경분을 전용 `kimi/*` 브랜치에서 정리·커밋·통합(`main`). *(그래야 클라우드 `daily_ews_batch.yml`이 최신 `preprocess_signals.py` 로직을 사용함)*
  - `bridge_preprocess_lanes.py`가 `ubuntu-latest` + `requirements.txt` 환경에서 외부 API/로컬 DB 없이 완주되는지 확인.
- **주의**: `daily_ews_batch.yml`이 `data/automation/*`를 자동 커밋하므로, 로컬에서 전처리 작업 시 먼저 `git pull` 필수.

### 세션 4 · Database and Evidence Store (Kimi Code 전담, `docs/SESSION_PROMPTS.md` §4)
- **참고 문서**: `docs/current/DATABASE_SETUP.md`, `docs/current/EVIDENCE_WRITER_CONTRACT.md`
- **해야 할 일 (2단계)**:
  - GitHub Secrets(`SUPABASE_DB_URL` 등)를 이용해 `daily_ews_batch.yml`에서 **Supabase PG 17 (`intl_analysis` 스키마)**로 일일 스냅샷을 직접 적재하는 스텝 설계.
  - `PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md` §4의 **T+7/T+30 후속 추적(`outcome_followup`)** 저장 위치(Supabase/PG 테이블 vs append-only CSV) 확정.
- **주의**: 평문 비밀번호·토큰을 워크플로우나 코드에 절대 커밋하지 말 것.

### 세션 5 · Dashboard and Reports (Antigravity 전담, `docs/SESSION_PROMPTS.md` §5)
- **참고 문서**: `docs/current/DASHBOARD_SESSION_PROMPT.md`
- **해야 할 일 (3단계)**:
  - `daily_ews_metrics_log.csv`가 며칠치 누적되면 정적 HTML 대시보드(`generate_dashboard_v2.py`)에 일별 `pending Alert Rate` / `Abstention(보류)` 추이 미니 차트 추가 (단, `pending`은 공식 Alert Rate가 아님을 명시).
  - GitHub Actions에서 `output/dashboard/index.html`을 **GitHub Pages**로 자동 배포하는 잡 설계.

### 세션 6 · Validation and QA (Kimi Code 전담, `docs/SESSION_PROMPTS.md` §6)
- **참고 문서**: `docs/current/VALIDATION_PLAN.md`, `docs/advisor_meeting/PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md`, `docs/advisor_meeting/STAGE1_BLIND_REVIEW_PROCEDURE.md`
- **해야 할 일**:
  - `data/validation/pending_blind_review_stage1.csv`(2026-12-24 최신 추출 완료, 현재 **0/7**)의 사람 블라인드 검수 잠금 진행.
  - `daily_ews_metrics_log.csv`의 `alert_fatigue_flag == WARNING_HIGH_PENDING_RATIO`(50% 초과) 발생 시 `data/false_alarm_missed_signal_log.csv`에 append-only 기록.
  - `record_daily_ews_metrics.py`가 Stage 1 잠금 건수를 올바르게 읽고, 분모 0일 때 `측정 대기 (N=0)`을 유지하는지 상시 감시.

### 세션 8 · Professor Kang Lab Track (`docs/SESSION_PROMPTS.md` §8)
- **참고 문서**: `prof_kang_project/SESSION_GUIDELINES.md`, `prof_kang_project/README.md`
- **해야 할 일**:
  - 개인 포트폴리오 코드/문서와 **분리 유지**한 채, 교수님 피드백(`20261210_bofa_early_warning_feedback.md`)에 대한 후속 대응으로 *"노트북 의존성 제거 + 분모/보류율 자동 누적 파이프라인 설계"*를 학술 보고서·방법론 초안 재료로 활용. *(실측 KPI 수치는 Stage 1 잠금 전 절대 기재 금지)*

### 세션 10 · AI Agent Operations (`docs/SESSION_PROMPTS.md` §10)
- **참고 문서**: `docs/current/AI_AGENT_SESSION_PROMPT.md`
- **해야 할 일**:
  - GitHub Repository Settings → Secrets에 `DISCORD_WEBHOOK_URL` 등록(선택, 등록 즉시 일일 EWS 요약 푸시 알림 활성화).
  - S20 Ultra(Termux) 상시 수집 상태 및 `daily_pipeline.yml`(07:00 KST) → `daily_ews_batch.yml`(07:30 KST) 스케줄 정합 유지.

---

## 3. 아직 결정/승인이 필요한 사항
- [ ] GitHub Secrets에 `DISCORD_WEBHOOK_URL` 등록 여부 (세션 10 / 사용자)
- [ ] `daily_ews_batch.yml` 및 `record_daily_ews_metrics.py`를 `main`에 커밋·푸시해 내일 07:30 KST부터 자동 가동할지 여부 (사용자 승인)
- [ ] 2단계(`SUPABASE_DB_URL` 자동 적재) 착수 시점 및 `outcome_followup` 저장 형식 (세션 4)
