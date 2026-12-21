# [초안·승인 대기] VALIDATION_PLAN §10.4.4 강제 트리거 표에 T9/T10 행 추가

- **작성**: 검증·QA(qa_single_01), 2026-12-17
- **성격**: **작성안 초안** — `docs/current/VALIDATION_PLAN.md` 최종 반영은 **사용자 승인 후**에 한다.
- **구현 상태**: 코드에는 이미 반영 완료(`scripts/validation/run_multi_judge_audit.py` commit `d0769c8`, 미커밋 변경 포함). 오프라인 재계산으로 검수 대상 6→7 전환 확인(`data/validation/trigger_recheck_20261217.json`, schema_ok=true, 모델 호출 없음).
- **사유**: 문서-코드 정합 — 트리거가 코드에만 존재하면 §10.4.4가 "실제 발동 기준"을 설명하지 못해 랩 검수·외부 감사 근거가 어긋난다.

---

## 1. 추가할 표 행 (§10.4.4 사람 검수 강제 트리거 표, T8 뒤에 삽입)

| ID | 조건 | 비고 |
| --- | --- | --- |
| T9 | NIM 2차 심층 감사(550B Ultra)의 `inference_verdict` ∈ {overstated, insufficient}. 단, Gemma `worst` ∈ {unsupported, unverifiable_source_missing}이면 NIM 판정을 무시한다 | NIM은 비판관 축의 2차 심층 감사(§10.4.2). 근거 기반이 INVALIDATED된 주장에 대한 NIM 재판정은 T2와 이중 규칙을 만들어 충돌만 일으키므로 제외. `should_escalate_to_nim`도 동일 기준으로 NIM 호출 자체를 스킵하므로 트리거와 에스컬레이션 정책이 일치 |
| T10 | `rule_recommended_decision` ≠ 재판관 `recommended_decision` (양쪽 모두 유효 값 {accept, revise, reject}_candidate일 때) | 규칙 롤업은 T1–T8 등가 조건에서만 도출해 `rule_vs_judge_kpi`의 run 간 비교를 유지하고, 불일치 표면화는 T10이 검수 지정으로 담당. **불일치는 오류 확정이 아니라 감사 지정**(§10.4.4 기존 원칙 그대로) |

## 2. 표 밖 문구 보강안 (같은 절 내)

1. **§10.4.4 트리거 표 아래 1문단 추가안**:
   > T9/T10은 1차 3심제 이후 단계(재판관 종합, 선택적 NIM 2차 심층 감사)의 출력을 거버넌스에 접합한다. 두 트리거는 `triggers` 목록에만 추가되며 `rule_recommended_decision`(KPI 롤업 비교값)을 바꾸지 않는다 — KPI 수치의 감사 run 간 비교 가능성 유지가 목적이다. NIM·재판관 출력이 없는 실행(스킵·호출 실패 포함)에서는 T9/T10이 발동하지 않으며, 이 경우 결과는 기존 T1–T8 동작과 동일하다.
2. **§10.4.2 재판관 행 "주요 감사 역할" 보충안**: "3심 판정·트리거 종합 → 사람 검수용 권고 결정" 뒤에 "(권고는 T10으로 규칙 롤업과의 불일치를 검수 지정)"을 병기.
3. **§10.4.6 보고 KPI 목록에 추가안**: "T9(NIM 2차 판정) 발동 건수 및 사람 판정 비율", "T10(규칙↔재판관 불일치) 발동 건수 및 사람 판정 비율" — 분모는 기존 규칙(사람 검수 완료 경보 수) 그대로.

## 3. 근거 (구현·검토 이력)

1. **코드**: `evaluate_triggers()` docstring과 T9/T10 블록(`run_multi_judge_audit.py` L585–650), `apply_escalation_triggers()`(L662–) — 주석에 설계 근거(이중 규칙 방지, KPI 롤업 고정)가 명시돼 있다.
2. **QA 의견서**: `data/validation/qa_rule_vs_judge_opinion_20261210.md` §3 — VAL-20261210-06(NIM verdict의 트리거·롤업 반영 기준 명확화)가 T9로, 규칙↔재판관 불일치 2건(Middle_East·US_Policy_Tech)이 T10으로 해소된다.
3. **검증**: `trigger_recheck_20261217.json` — US_Policy_Tech `needs_human_review` false→true(T10), Middle_East T8→T8+T9+T10, Russia·China +T9, 전체 6→7. 기존 T1–T8 트리거 값은 전 권역 동일(legacy_base_trigger_mismatches=[]).

## 4. 의도적으로 하지 않는 것

- T9/T10을 `derive_rule_recommended_decision()`의 입력으로 쓰지 않는다 — 롤업이 바뀌면 과거 감사와 KPI 비교가 불가능해진다(코드 주석과 동일).
- 3모델 다수결 도입, 자동 accept/reject 규칙 추가, T1–T8 조건 변경 없음.
- 이 초안은 성능 주장이 아니다 — Stage 1 사람 검수(현재 0/7) 완료 전까지 T9/T10 발동은 "검수 지정"일 뿐 품질 증거로 쓰지 않는다(§10.4.6).

## 5. 승인 체크리스트 (사용자)

- [ ] 표 행 문구(T9/T10 조건·비고) 확정
- [ ] §2 문구 보강 3건 반영 여부
- [ ] 반영 시 `VALIDATION_PLAN.md` 헤더 기준일 갱신(예: "T9/T10 추가 2026-12-17")
- [ ] 세션 7(포트폴리오 서사)에 검증단 설명 문구 맞춤 트리거 전달
