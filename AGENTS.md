# AGENTS.md - Multi-Agent Operating Protocol (Hermes / Antigravity / Cursor)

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

## 4. Antigravity ↔ Qwen Code 병행 연동 규칙 (충돌 방지)
1. **Worktree / 브랜치 격리 (공유 통합 브랜치 = `main`)**:
   - **공유 통합 브랜치**: `main` (`origin/main`이 단일 기준선이며, 양쪽 모두 작업 시작 전 `origin/main`을 기준으로 분기한다.)
   - **Qwen Code 작업 보관**: `.qwen/worktrees/*` 내 전용 `qwen/*` 브랜치에서만 작업·커밋한다. (`.qwen/`은 `.gitignore`로 커밋 제외)
   - **Antigravity 작업 보관**: 전용 `antigravity/*` 브랜치(또는 통합 시 `main` 워킹트리)에서 작업·커밋한다.
2. **파일·디렉터리 소유권 분리 (동시 수정 금지)**:
   - **Qwen Code 전담**: `scripts/db/*`, `tests/*`, `data/validation*.csv`, `scripts/automation/preprocess_signals.py`
   - **Antigravity 전담**: `scripts/dashboard/*`, `scripts/analysis/spatial_risk_overlay.py`, `config/spatial/*`, `output/dashboard/*`, `scripts/notion/*`
   - 작업 시작 전 `git status -sb`와 `AGENT_SYNC.md` 상단을 확인해 상대가 수정 중인 파일을 동시에 건드리지 않는다.
   - `AGENT_SYNC.md` 보드 갱신과 최종 `origin/main` 푸시는 통합 시점에 한 번에 반영한다.
3. **작업 연동 절차**:
   - Qwen Code / Antigravity 각자 전용 브랜치(`qwen/*`, `antigravity/*`)에 작업물 보관·커밋 → 통합 시 `main`에서 `git merge --no-ff`로 병합 → `py_compile` 검증 후 `origin/main` 푸시.
