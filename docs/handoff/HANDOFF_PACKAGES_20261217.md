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

### 세션 2-1 (전처리) / 6 (QA) / 7 (포트폴리오)

현 시점 신규 착수 과제 없음 — 유지보수 레인. 열릴 경우 공용 4줄 프롬프트(docs/SESSION_PROMPTS.md §0-1)로 충분:

```text
PROJECT_CONTEXT.md와 AGENT_SYNC.md 최상단(Active Work Board + 최신 handoff)을 읽고, 네 담당 영역의 최신 후속 작업부터 이어서 진행해줘.
자기 담당이 아닌 파일은 수정하지 말고, 승인 대기 항목은 실행 전에 물어봐.
끝나면 AGENT_SYNC.md에 handoff 5줄만 남겨줘.
```
