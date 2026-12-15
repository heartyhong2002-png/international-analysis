# tev1 재감사 + v2 재채점 실행 체크리스트 (2026-12-07 작성, 실행 대기)

작성 트랙: LLM 분석·경보 산식(역할 3) · 기준 tip: `d8a7b92`
**상태: 실행 금지 — 게이트 미달.** 12-07 실측 자유 RAM **4.2GB** < 요구 **6GB** (파견 시점 ~1GB에서 변동). 아래 전제 충족 전 어떤 단계도 실행하지 않는다.
선행: `SIGNAL_GAP_V2_IMPACT_ANALYSIS_20261203.md` §4-2 · `SIGNAL_GAP_WEIGHT_REVIEW_20261202.md` §7

## 0. 실행 전제 (하나라도 미충족이면 보류 보고)

- [ ] 자유 물리 RAM **≥6GB** — `powershell -NoProfile -Command "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB"` (tev1 가중치 ~4.5GB + 여유)
- [ ] QA recheck(12-07) **결론 수령** — 계수 0.75/0.5 조정 여부·TWN-02 처리·큐 재생성 시점 결정. 결론 전 재채점 금지(산식 동결)
- [ ] Ollama 기동 + `tev1:latest` 등록 — `curl http://localhost:11434/api/tags` (또는 python urlopen). **모델 pull 금지**(대량 pull 금지 규약)
- [ ] 다른 모델 상주 없음(순차 로딩 원칙) — 직전 감사/분석 프로세스 종료 확인
- [ ] 실행 위치: **메인 체크아웃** `C:\dev\international-analysis` (워크트리 아님 — `.env`·DB 접근·최신 tip 필요), `.venv` Python 3.13

## 1. tev1 동결 10건 재감사 (LLM 레인)

```
.\.venv\Scripts\python.exe scripts\validation\backtest_tev1.py
```
- [ ] 10건 순차 호출 완주 확인(`successful_calls=10`). **HTTP 500 `ggml ... alloc buffer` 발생 시 즉시 중단·재시도 금지** — "메모리 확보 필요" blocked 보고
- [ ] 쓰기 가드 동작 확인: 0건 성공이면 `data/tev1_backtest_results_error_run.json`으로 분리되고 11-13 이력(`tev1_backtest_results.json`) 무손상
- [ ] 결과 JSON의 `gate`·`performance_claim_allowed=false` 유지 확인 (G4는 QA provenance 반영 전까지 0/10)
- [ ] 산식 v2 기준 단계 기록: UKR-02·TWN-01 경보, TWN-02 주의(QA 안건), accept 3건 무변화 — **감사 지표일 뿐 정확도 보고 금지**

## 2. 게이트 재평가 (오프라인, RAM 무관)

```
.\.venv\Scripts\python.exe scripts\validation\backtest_tev1.py --check-gate
```
- [ ] QA가 Stage 1 잠금 완료한 건만 컨트롤타워가 `CASES[].review_provenance`에 반영 후 재평가 (LLM 세션은 라벨 기입 금지)
- [ ] G2 잔여 실패 1건(`BT-2026-USCN-02` http URL) 처리 방향 QA 결정 기록

## 3. QA 큐 처리 (세션 6 소유 — LLM 레인은 발행만)

- [ ] **QA 결론 전 `--export-qa-queue` 재생성 금지** — v2에서 TWN-02가 T8로 내려가 검수 가시성 상실(메모리 규약)
- [ ] QA 결론 후 재생성 시 TWN-02 표본 포함 여부 QA 결정 반영, 마스킹 규약(§10.4.3) 유지 확인

## 4. v2 생산 재채점 (LLM 레인 — RAM 피크 ~5GB, 순차)

```
.\.venv\Scripts\python.exe scripts\analysis\analyze_signal_gap.py
```
- [ ] 입력 RSS 최신성 확인(`data/signal_gap/rss_signal_gap_latest.csv` 영수증) — 낡은 입력이면 수집 레인 재수집 선행
- [ ] 3-Tier(qwen2.5→exaone3.5/llama3.1) 순차 완주, 권역별 `scoring_version=early-warning-v2`·`verification_state`·`gap_verification_factor` 필드 기록 확인
- [ ] 잠정 매핑 상한(PARTIAL) 유지 확인 — CROSS_VERIFIED 승격은 `CROSS_VERIFIED_INTEGRATION_DESIGN_20261207.md` 승인·구현 전까지 **개통 금지**
- [ ] 산출물 `signal_gap_analysis.json`을 대시보드에 직접 승격 금지(Stage 1 미완료 규약)

## 5. DB 적재 → 공식 뷰 → 대시보드 (타 레인 인계)

- [ ] **DB 레인**: `evidence_writer`(PostgreSQL 우선) 적재 — `scoring_version` v1/v2 혼재 표시 유지, 완료 판정만 append-only. 적재 전 `check_evidence_layer.py` 경고 3건(운영 run 876h 경과·fixture 불일치·issue_key 표기 충돌) 처리 상태 확인
- [ ] **대시보드 레인(ANTIGRAVITY 관할 확인 후)**: 공식 뷰 행 생성 후 HTML 재생성
- [ ] **QA 레인**: 다자간 검증단 재실행(`run_multi_judge_audit.py` — in-progress `critic-ablation-and-rule-kpi` 작업과 소유권 조율), `validation_backtest_log.csv` 신규 행 append(기존 행 불변)

## 6. 기록·보고

- [ ] 컨트롤타워: `AGENT_SYNC.md` handoff 1블록 + 보드 줄 1개 (LLM 세션은 보드 편집 금지)
- [ ] 보고에 게이트 상태(G4 x/10) 먼저 명시, 수치 단독 인용 금지
- [ ] 실패/보류 시 원인(RAM·모델·입력 신선도)과 재시도 조건을 기록 — 은닉 금지

## 중단 조건 (즉시)

| 조건 | 조치 |
|---|---|
| 자유 RAM <6GB (실행 전) | 시작 금지, 보류 보고 |
| HTTP 500 ggml alloc 실패 | 재시도 금지, blocked 보고 + 이력 보호 확인 |
| 실행 중 RAM 고갈 징후(스왑 급증) | 중단, 순차 로딩 원칙 위반 여부 점검 |
| QA 결론 미수령 | 1·4단계 금지(0·2·3의 오프라인 점검만 허용) |
