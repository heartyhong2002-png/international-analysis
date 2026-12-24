# AGENTS.md - Multi-Agent Operating Protocol (Hermes / Antigravity / Kimi Code / Qwen Code)

## 1. Paths & Environment
- **Workspace**: `C:\dev\international-analysis` (Desktop Junction: `C:\Users\홍준기\Desktop\international-analysis`)
- **Python**: `C:\dev\international-analysis\.venv\Scripts\python.exe`
- **State Docs**: `PROJECT_CONTEXT.md`, `AGENT_SYNC.md`

## 2. Key CLI Commands
- 전체 수집기 1회 실행: `c:\dev\international-analysis\.venv\Scripts\python.exe scripts/collection/run_phone_collector.py --once`
- 반도체 시장/장비주/DRAM: `c:\dev\international-analysis\.venv\Scripts\python.exe scripts/collection/fetch_semiconductor_market.py`
- 블루스카이 테크/규제 속보: `c:\dev\international-analysis\.venv\Scripts\python.exe scripts/collection/fetch_bluesky_public.py`
- 조기경보 신호 전처리: `c:\dev\international-analysis\.venv\Scripts\python.exe scripts/automation/preprocess_signals.py`
- DB 컨테이너 기동(PostgreSQL 16 + pgvector): `docker compose up -d` — 미기동 시 증거 계층은 MySQL(localhost:3306)로 폴백
- 노션 전체 동기화: `c:\dev\international-analysis\.venv\Scripts\python.exe scripts/notion/notion_manager.py --all`

## 3. Database & MCP (`international_analysis` DB)
- **주 백엔드**: PostgreSQL 16 + pgvector (Docker `docker-compose.yml`) — 증거 계층은 `scripts/db/db_conn.py` 경유 **PG 우선·MySQL 폴백**(`--backend` 플래그). 권위 근거: `docs/current/DATABASE_SETUP.md` §3·§4, `docs/current/EVIDENCE_WRITER_CONTRACT.md`
- **MCP Tools (MySQL)**: `mcp_mysql_execute_sql`, `mcp_mysql_get_schema_info`, `mcp_mysql_get_table_sample` — MCP의 PG 전환은 미결정(검토 필요)
- **Key Tables**: `alert_events`, `rss_signal_gap`, `maritime_chokepoint_signals`, `cross_verified_events`, `financial_proxy`
- **주의**: Docker Desktop 미기동 시 PG 접속 시도가 오래 블록될 수 있음(2026-12-02 실측) — DB 작업 전 `docker ps` 확인, 필요 시 `DB_BACKEND=mysql` 지정

## 4. Antigravity ↔ Kimi Code (및 Qwen Code) 병행 연동 규칙 (충돌 방지 · 상호 열람)
1. **Worktree / 브랜치 격리 (공유 통합 브랜치 = `main`)**:
   - **공유 통합 브랜치**: `main` (`origin/main`이 단일 기준선이며, 양쪽 모두 작업 시작 전 `git fetch origin` 후 `origin/main`을 기준으로 분기한다.)
   - **Antigravity 작업 보관**: 전용 `antigravity/*` 브랜치에서만 작업·커밋한다.
   - **Kimi Code 작업 보관**: 전용 `kimi/*` 브랜치(또는 별도 worktree)에서 작업·커밋한다. (기존 `qwen/*`는 `.qwen/worktrees/*` 보관용)
2. **파일·디렉터리 소유권 분리 (동시 수정 금지)**:
   - **Antigravity 전담**: `scripts/dashboard/*`, `scripts/analysis/spatial_risk_overlay.py`, `config/spatial/*`, `output/dashboard/*`, `scripts/notion/*`
   - **Kimi Code 전담**: `scripts/collection/*`, `config/source_registry/*`, `scripts/automation/preprocess_signals.py`, `scripts/db/*`, `tests/*`, `data/validation*.csv`
   - 작업 시작 전 `git status -sb`와 `AGENT_SYNC.md` 상단을 확인해 상대가 수정 중인 파일을 동시에 건드리지 않는다.
   - 공유 문서(`AGENT_SYNC.md`, `AGENTS.md`)는 충돌 방지를 위해 통합 시점 또는 Active Work Board/handoff 블록 추가 시에만 최소 수정한다.
3. **상호 결과물 열람 및 연동 절차**:
   - **상호 열람(읽기 전용)**: `main`에 병합된 결과물은 양쪽 모두 바로 읽고, 미병합 브랜치 결과물은 `git show <branch>:<path>` 또는 `git diff main...<branch>`로 체크아웃 없이 열람한다.
   - **작업 요약 공유**: 완료 시 `AGENT_SYNC.md` 상단 Active Work Board와 handoff 블록에 변경 파일·검증 결과·후속 필요 사항을 남긴다.
   - **통합**: 각자 전용 브랜치(`antigravity/*`, `kimi/*`)에 커밋 → 통합 시 `main`에서 `git merge --no-ff` 병합 → `py_compile` 검증 후 `origin/main` 푸시.
