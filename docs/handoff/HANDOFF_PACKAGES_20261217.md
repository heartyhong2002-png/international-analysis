# 세션별 인수인계 패키지 (2026-12-17, 기준 tip `528337f`)

각 코드블록을 해당 외부 세션(Qwen Code / Cursor / ANTIGRAVITY) 첫 메시지로 붙여넣는다.
서브세션(Kimi Code 컨트롤타워 파견) 용도라면 `scripts/ops/handoff_brief.py --prompt <role>`으로 자동 생성 가능.

---

## 세션 2 (수집·파이프라인)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 2(수집·파이프라인)다. (git tip: 528337f 기준, qwen/* 브랜치는 전부 main에 병합 완료)

[과제] config/source_registry/government_sources.yaml에 이미 등록된 선택 수집기 `us_govinfo_api`·`us_sec_edgar_api`의 실제 수집기를 구현하고, 12-05 이후 미갱신인 원천(Congress.gov·GovInfo·SEC EDGAR·Bluesky)을 재수집한다.

[필수 확인] 12-14 Qwen Code 전처리 handoff — 의회·GovInfo·EDGAR·블루스카이 입력이 12-05 스냅샷에 멈춰 있어 전처리 재생성이 정처된 상태. EDGAR는 요약 폰백 문장이라 metrics 추출률(4.7%)이 낮으니 filing 본문 수치 보존 여부를 함께 검토.

[스코프] 수정: scripts/collection/*, config/source_registry/* / 금지: 전처리·DB·대시보드 코드, Alert Level 산정, 기본 파이프라인 무단 추가(선택 플래그 경유)
[실행 제약] API 키가 있는 .env는 메인 체크아웃(C:\dev\international-analysis)에만 있음 — worktree에서 실행하면 거짓 AUTH_REQUIRED. 수집 완료 후 전처리 세션(2-1)에 재생성 트리거를 보드에 남길 것.
[검증] py_compile + --limit 3 드라이런 + 영수증(receipt) 정상 발행 확인
```

## 세션 3 (LLM 분석·경보 산식)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 3(LLM 분석·경보 산식)다. (git tip: 528337f)

[배경] 12-17에 검증 트리거 T9(NIM 2차 판정)/T10(규칙↔재판관 불일치)이 이미 구현·병합됨(commit d0769c8, scripts/validation/run_multi_judge_audit.py). 오프라인 재계산으로 US_Policy_Tech 검수 지정 전환 확인 완료.

[과제 — 우선순위 순]
1. NIM 2차 판정을 재판관(mistral) 프롬프트에 주입 (VAL-20261210-06: 현재 재판관이 NIM 결과를 모른 채 판결 — ruling_rationale와 gemma 입력 불일치 사례)
2. 차기 라이브 감사(4모델+NIM, --nim-escalate) 실행으로 T10 발동 시 KPI 불일치 2건이 검수 큐에 자동 편입되는지 운영 확인 → data/validation/multi_judge_audit_latest.json 갱신
3. 2026-10-27 이후 stale인 운영 scoring run(RS-20261027143228-3f787bb6)을 최신 canonical_signals(Standard 503/High 88)로 재생산 — evidence_writer 계약 §8 매핑표 경유, --validate-only → --dry-run 순

[스코프] 수정: scripts/analysis/*, scripts/validation/* / 금지: 산식·임계값 사후 조정, VALIDATION_PLAN 문서(변경 제안으로만 보고), DB 직접 쓰기(증거 계층은 계약 writer만)
[검증] py_compile + tests/test_cross_verified_wiring.py + (감사 실행 시) 스키마/호출 오류 0건
```

## 세션 4 (DB·증거 저장소)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 4(DB·증거 저장소)다. 12-14 handoff의 승인 대기 4건이 아직 열폐 있음 — 사용자가 이번에 승인했다고 가정하고 진행 전 각 항목을 한 번 더 확인해줘.

[과제] ① load_validation_audit dry-run 통과분(백테스트 6 + 오탐/미탐 14 = 20건) 실제 적재 ② 라이브 TEST fixture 재구성(cleanup --execute → ensure → verify, 점수 9→4·config_hash 헥스화) ③ AGENTS.md §3 MCP MySQL→PG 전환 여부 검토안 작성(실제 전환은 별도 승인)
[주의] 운영 DB 쓰기는 위 항목만. 삭제성 작업(fixture cleanup)은 실행 전 명령어를 보여주고 확인받을 것. docker ps로 PG 컨테이너 상태 먼저 확인.
[검증] 적재 후 check_evidence_layer.py로 뷰 행 수·fixture 누출 0건 확인
```

## 세션 5 (대시보드·보고서)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 5(대시보드·보고서)다. (git tip: 528337f)

[과제] 12-17에 "사람 검수 일치율 66.7%" 카드의 라벨 정정(commit 2511f8c)은 완료됐으나, GIS 섹션 타일만 12-09 spatial 스냅샷(308/419건·63건)에 머물러 있음. run_pipeline.py --prototype-refresh 전체 경로를 실행해 GIS 스냅샷을 최신으로 갱신하고 output/dashboard/index.html을 재생성해줘.

[주의] Alert Level은 v_dashboard_current_alerts만 읽기. spatial_risk_overlay.py는 네 세션 소유 파일이므로 수정 가능하나 where_granular(전처리 12-14 신규 필드, 팹·항만·수도 좌표 27개)를 macro_region_centroid와 구분해 소비하는 연계를 이번에 검토해줘 — GIS 소유 파일과 전처리 산출물이 처음 맞물리는 지점이다.
[검증] 재생성 후 HTML에서 GIS 타일 수치가 12-16 스냅샷과 일치하는지 확인
```

## 세션 8 (강송희 교수님 트랙)

```text
prof_kang_project/README.md와 feedbacks/20261210_bofa_early_warning_feedback.md를 먼저 읽어줘. 너는 세션 8(강송희 교수님 연구 트랙)이다.

[배경] 12-10 교수님 피드백(BofA 조기경보 지표 비평, 안광섭 교수 글 공유)의 Action Item 3건이 prof_kang_project/README.md에 등록돼 있고, 프로젝트 본체(international-analysis)에서는 T9/T10 트리거·톤검수 라벨 정정 등 "분모를 드러내는" 개선이 12-17에 완료됐다.

[과제] ① Action Item #1(VALIDATION_PLAN·논문 방법론에 Precision/Base Rate/Alert Rate '분모 검증' 원칙 명시) 초안 작성 — prof_kang_project/paper/에 ② 차기 진행보고서 서론에 BofA 비평 문제의식 연결段落 초안 ③ 12-17 본체 개선사항을 교수님 보고용 3줄 요약으로 정리
[금지] scripts/·config/·DB·대시보드 코드 수정, 예측 적중 주장, 본체 포트폴리오 문서와 혼합
```

---

### 세션 2-1 (전처리)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 2-1(전처리·필터링)이다. (git tip: 528337f, canonical_signals는 12-16 기준 Standard 503 / High 88으로 재생성 완료 상태)

[현재 상태] Congress.gov·GovInfo·SEC EDGAR FAST 브릿지와 배터리·곡물 사전, where_granular(27개 좌표)·event_thread_key·top_keywords까지 모두 main에 병합 완료. 코드 대규모 추가는 끝난 상태.

[과제 — 유지보수 우선순위]
1. 잔존 오분류 1건: "Romance Scam Prevention Act"가 entertainment_sports_noise로 배제되는 라벨 개선 — 규칙만 최소 수정, --self-test로 회귀 확인
2. 수집 세션(2)의 12-05 이후 재수집이 완료되면(보드에 트리거가 올라오면) standard+high 재생성 실행 — GIS 세션(5)이 where_granular를 소비 중이므로 재생성 후 AGENT_SYNC에 수치 기록
3. metrics 커버리지(standard 4.7%) 저조 원인이 EDGAR 요약 폰백 문장임을 확인했으니, 수집 세션의 filing 본문 수치 보존 결과를 보고 받는 것으로 대기(직접 수집기 수정 금지 — 수집은 세션 2 소유)

[스코프] 수정: scripts/automation/preprocess_signals.py, scripts/pipeline/bridge_preprocess_lanes.py, data/automation/* / 금지: scripts/collection/*, dags/*, DB DDL, 대시보드, Alert Level 산정
[검증] preprocess_signals.py --self-test + 양 모드 재실행(재생성 건에 한함, 약 7분 소요)
```

### 세션 6 (QA·검증)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 6(검증·QA)이다. (git tip: 528337f)

[배경] 12-17에 T9/T10 트리거가 코드에 구현됐으나 VALIDATION_PLAN §10.4.4 표에는 아직 미반영(승인 대기). 오프라인 재계산으로 검수 대상 6→7 확인 완료(data/validation/trigger_recheck_20261217.json).

[과제 — 우선순위 순]
1. §10.4.4 표에 T9/T10 행 작성안 초안(코드 주석과 qa_rule_vs_judge_opinion_20261210.md §3을 근거로) — 문서 최종 반영은 사용자 승인
2. Precision·Base Rate·Alert Rate 측정 설계안: 교수님 피드백(BofA 비평, prof_kang_project/feedbacks/20261210_bofa_early_warning_feedback.md)의 Action Item #1을 QA 관점에서 구체화 — 경보 1건(RS-20261027143228) 기준으로 Alert Rate·분모 정의를 어떻게 둘지 1페이지 제안
3. Stage 1 사람 검수 사전 점검: human_blind_review.py --status와 pending_blind_review_stage1.csv 7건의 작성 준비 상태 확인 — 판정 자체는 사람(사용자·랩)이 하므로 세션은 점검·안내 문구 정리만

[스코프] 수정: data/false_alarm_missed_signal_log.csv(append-only), data/validation_backtest_log.csv(append-only), VALIDATION_PLAN.md(1번 초안은 별도 파일 제안 권장) / 금지: 기존 라벨 덮어쓰기, 검증 스크립트 코드 수정(검증 코드는 세션 3 소유), 게이트 전 성능 주장
[검증] CSV 17컬럼 정합 + --status 읽기 전용 확인
```

### 세션 7 (발표·포트폴리오)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단을 먼저 읽어줘. 너는 세션 7(발표·포트폴리오 문서화)이다. (git tip: 528337f)

[배경] PRESENTATION_PORTFOLIO_NARRATIVE.md에 §6 "현재 상태 — 2026-12-14 AGENT_SYNC 기준 사실"이 있으나 12-16~17 변경분이 빠져 있음: T9/T10 트리거 추가(d0769c8), 대시보드 톤검수 라벨 정정(2511f8c), 전처리 503/88 재생성, qwen/* 브랜치 전량 병합.

[과제]
1. §6 수치·사실 갱신 — 단, "자동 발령 완성" 금지 표현, Stage 1 0/7·운영 경보 1건(held_for_review) 등 미완료는 그대로 드러낼 것
2. 면접 예상질문 보강 1개: "사람 검수가 아직 0걸데 시스템 출력을 어떻게 신뢰하나요?" → T9/T10식 "불일치를 숨기지 않고 검수 큐로 본다"는 답변 흐름을 질문 대응 섹션에 추가
3. VALIDATION_PLAN §10.4.4 표가 T9/T10로 갱신되면(세션 6 초안→사용자 승인 예정) 서사 §6의 검증단 설명 문구도 함께 맞출 것

[스코프] 수정: docs/current/PRESENTATION_PORTFOLIO_NARRATIVE.md, docs/current/PORTFOLIO_AND_REPORT_GUIDE.md / 금지: 코드 구현, prof_kang_project/ 혼합, 미완료를 완성처럼 기술
[검증] 서사 내 수치가 AGENT_SYNC 최신 handoff와 일치하는지 항목별 대조
```

### 세션 9 (주간 리서치 브리프 — 선택)

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md를 먼저 읽어줘. 너는 세션 9(주간 리서치 브리프, 선택 과제)다.

[과제] OSINT·조기경보·공급망 리스크·LLM-as-a-judge 검증 방법론 관련 공개 논문·자료 2~3개를 한국어로 짧게 브리핑 — 특히 "경보 시스템의 Precision/Base Rate 평가"(BofA 사례 비평과 연계)나 "다자간 LLM 검증의 트리거 설계" 주제 우선. 각각 출처 URL, 핵심 주장, 우리 프로젝트에의 시사점 1줄, 한계 1줄.
[금지] 코드 수정, docs/history/의 폐기 방향을 현재 계획처럼 서술
[산출물] docs/handoff/weekly_research_brief_<오늘날짜>.md (새 파일 1개)
```

### 세션 10 (AI 에이전트 인프라)

```text
PROJECT_CONTEXT.md, AGENT_SYNC.md, AGENTS.md를 먼저 읽어줘. 너는 세션 10(AI 에이전트 인프라·운영)이다.

[배경] AGENTS.md §3에 "MCP의 PG 전환은 미결정(검토 필요)"이 남아 있고, S20 울트라 엣지 노드의 수집 데이터가 12-05 스냅샷에 정체(수집 세션 2의 재수집 과제와 연결).

[과제 — 점검 우선]
1. S20 울트라(Termux Ubuntu) Hermes Agent 게이트웨이 생존 확인 및 폰 수집기 최종 동기 시각 점검 — 12-05 이후 중단 원인이 폰 측 문제인지 확인해 보드에 기록
2. Discord 봇(헤른#3484) 연결 상태와 PC 게이트웨이 중복 실행 여부 확인 — PC 측은 개발 시에만
3. MCP MySQL→PG 전환 검토안 1페이지: 현재 MySQL MCP 도구 3종이 읽는 뷰들이 PG에도 있는지(migrate 시 14개 뷰 이관 완료) 대조표 + 전환 시 깨질 수 있는 경로 정리 — 실행은 하지 말고 검토안만(docs/handoff/MCP_PG_MIGRATION_REVIEW.md)

[금지] 유료 과금 모델 사용, Hermes 설정 파일의 토큰·키를 로그·커밋에 노출, docker/DB 설정 변경
[검증] 점검 항목별 명령어+결과를 보고에 기록(설정 파일 내용 출력 금지, 상태만)
```
