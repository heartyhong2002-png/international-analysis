# 산식 signal_gap 가중치 검토 제안서 (VAL-20261123-02·03 후속)

작성일: 2026-12-02 · 작성 트랙: LLM 분석·경보 산식(역할 3)
요청 출처: QA 이관 건 — `data/false_alarm_missed_signal_log.csv` VAL-20261123-02·03 (quick-elm 워크트리, 커밋 `59698bb`)
성격: **제안서**. 산식·임계값은 변경하지 않았다(§10.4.7 LLM 세션 산식 변경 금지). 확정 권한은 컨트롤타워+QA.

## 1. 문제 제기 (QA 요지)

- VALIDATION_PLAN §5: 신호 괴리율은 **탐색적 지표**이며 "충분한 동일 기간 표본과 사람 검수가 쌓이기 전까지 Critical 또는 Warning 자동 발령 기준으로 사용하지 않는다".
- 현재 `calculate_alert_assessment`: `risk = gap*0.40 + volume*0.25 + coverage*0.20 + agreement*0.15` — LLM 주관 `discrepancy_score` 기반 gap가 **최대 가중치(40%)로 경보 상향의 주 입력**.
- QA 사람 검수(2026-11-23, qa_single_01, 단일 검수자 잠정): `BT-2026-UKR-02`·`BT-2024-TWN-01` 모두 PARTIALLY_CONFIRMED 상태에서 산식 고경보(CRITICAL) → **revise(WARNING 적정)**, 해석 `overstated`.

## 2. 검토 결과 — 의심이 실측으로 뒷받침됨

1. **gap 입력의 판별력 부재 (생산 실행 실측)**: 2026-11-30 실행(`data/signal_gap/signal_gap_analysis.json`, analyzed_at 15:47~15:53)에서 분석된 4개 권역(Russia·China·Middle_East·US_Policy_Tech) **전부가 discrepancy_score=85 → risk 69.7 '경보' 동일**. 2026-11-13 실행도 동일 패턴(4권역 85.0). 이질적 권역들이 같은 점수로 수렴 = LLM이 85에 앵커링되며, 40% 가중 입력이 사실상 상수처럼 동작.
2. **verification_state 미반영**: tev1 상태 입력에는 `verification_state`가 들어가지만 **산식에는 전혀 사용되지 않음**. 사람 revise 2건의 공통 근거가 PARTIALLY_CONFIRMED였다는 점에서, 산식이 사람 검수자가 사용한 정보를 구조적으로 무시하고 있음.
3. **§5 정합성**: "확인 필요" 가드레일(evidence_sufficient)은 출처 **수량**만 점검하고 검증 **상태**는 점검하지 않아, §5의 '탐색적 지표' 제약이 산식 승격 경로에 구현되어 있지 않음.

## 3. 대안 시뮬레이션 (오프라인 재계산, 감사 용도)

동결 10건 입력으로 산식 로직을 복제·파라미터화해 재계산(`scratch/recompute_gap_weight_options.py`, baseline은 실제 `calculate_alert_assessment`와 전 건 일치 검증). **게이트 `backtest-gate-v1` 미충족(G4 0/10) 상태의 advisory 시뮬레이션이며 정확도·성능 주장이 아님.** 사람 기대값은 QA 완료 검수 5건(revise 2·accept 3)만 사용.

| case | 현재 | A: 재배분(.25/.30/.25/.20) | B: 검증계수(1.0/0.75/0.5) | C: 비CROSS gap상한70 | QA 사람 기대 |
|---|---|---|---|---|---|
| BT-2026-UKR-02 | 고경보 | 고경보 | **경보** | 고경보 | 경보(revise) |
| BT-2024-TWN-01 | 고경보 | 고경보 | **경보** | 고경보 | 경보(revise) |
| BT-2024-REDSEA-01 | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요(accept) |
| BT-2026-USCN-02 | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요(accept) |
| BT-2026-ALLY-02 | 관찰 | 주의 | 관찰 | 관찰 | 관찰(accept) |
| BT-2026-TWN-02 | 경보 | 경보 | **주의** | 경보 | (미검수) |

- 검수 기대 5건 일치: 현재 3/5 · A 2/5 · **B 5/5** · C 3/5
- 현재 대비 단계 변화: A 1건(ALLY-02 관찰→주의, QA accept와 충돌) · **B 3건(UKR-02·TWN-01 하향 = 의도한 보정, TWN-02 경보→주의 = 부작용 후보)** · C 0건(무효과)

## 4. 제안 (우선순위 순)

1. **[권고] 안 B — 검증상태 계수 도입**: `signal_gap_score = clamp(discrepancy) × (0.5+0.5×comparability) × f(verification_state)`, `f = {CROSS_VERIFIED: 1.0, PARTIALLY_CONFIRMED: 0.75, UNVERIFIED: 0.5}` (계수값은 확정 아님 — QA 해석 수위 검토 대상). 산식 시그니처에 `verification_state` 추가 필요. 근거: 사람 검수자가 실제로 사용한 정보를 산식에 반영, §5의 '탐색적 지표' 제약을 승격 경로에 구현, revise 2건 보정 + accept 3건 무손상.
   - **부작용 명시**: TWN-02(미검수, 저자 잠정 accept) 경보→주의 하향. 임계값 확정 전 QA가 이 건을 표본에 추가해 검토할 것.
2. **[병행] gap 입력 품질 개선**: discrepancy_score의 85 앵커링 문제 — Stage 1 프롬프트에 권역별 비교 근거 개수·방향성을 요구하고, 0~100 연속값 대신 밴드(낮음/중간/높음) 출력 후 중앙값 매핑하는 안 검토(안 C의 상한 방식은 시뮬레이션상 무효과).
3. **[비권고] 안 A(단순 재배분)**: revise 2건을 보정하지 못하고 ALLY-02에서 QA accept와 충돌하는 하향 유발.

## 5. 확정 절차 (제안 이후)

1. QA(§10.4.7 해석 수위 소유)가 안 B 계수값·TWN-02 부작용 검토 → 컨트롤타워 승인.
2. 승인 시 산식 소유 트랙이 `calculate_alert_assessment` 구현 변경 + `SCORING_VERSION` 상향(`early-warning-v2`).
3. 변경 후 동결 10건 재감사 + 다자간 검증단 재실행, `validation_backtest_log`에 신규 행 append(기존 행 불변).
4. **Stage 1 검수 완료·게이트 충족 전까지 어떤 수치도 성능으로 보고 금지.** 시뮬레이션 일치도(5/5)는 단일 검수자 잠정 라벨 기준이며 독립 정확도가 아님.

## 6. 이번 검토의 한계

- 동결 10건은 합성 벤치마크(VAL-20261123-04·05·06: placeholder URL·날짜 불일치·섹션 레벨 URL 다수)로, 실데이터 기반 검증이 아님.
- 사람 라벨 5건 모두 단일 검수자 잠정(`single_reviewer_provisional`)·open review(눈가림 미적용).
- 안 B의 계수(0.75/0.5)는 임의 선정값이며 민감도 분석 미실시.

## 7. 실행 결과 (2026-12-02 사용자 승인 — 안 B 구현)

- **구현 완료**: `calculate_alert_assessment`에 `verification_state` 선택 인자 + `VERIFICATION_GAP_FACTORS`(CROSS_VERIFIED 1.0 / PARTIALLY_CONFIRMED 0.75 / UNVERIFIED 0.5) 적용. `SCORING_VERSION` → **`early-warning-v2`**. 미지정(None)은 계수 1.0으로 하위 호환(`analyze_signals.py` 등 기존 호출 무영향), 미등록 상태값은 UNVERIFIED(0.5) 처리.
- **생산 경로 잠정 매핑**: `_provisional_verification_state` — 공식·독립 양측 신호 + 근거 문장 ≥2 → PARTIALLY_CONFIRMED, 그 외 UNVERIFIED. CROSS_VERIFIED는 `cross_verify_events` 연동 후만 부여(후속 과제). 11-30 실행 입력 재현 시 4권역 '경보' 단계 유지, 점수만 하향(69.7→63.9).
- **백테스트 연결**: `backtest_tev1.compute_formula`가 동결 사례의 `verification_state`를 전달. 오프라인 검증 전 건 통과 — UKR-02·TWN-01 고경보→경보(QA revise 부합), accept 3건·CROSS_VERIFIED 고경보 3건 무손상, **TWN-02 경보→주의(부작용 확정)**.
- **TWN-02 처리**: 기존 v1 큐(`data/validation/pending_backtest_review_stage1.csv`)에 FORMULA_REVIEW로 이미 포함 — QA가 recheck(2026-12-07)에서 검토한다. v2 산식으로는 주의(T8 표본)로 내려가므로 **QA 검토 전까지 v1 큐를 재생성하지 않는다**.
- **라이브 tev1 재감사 보류**: 자유 RAM 2.2GB < tev1 로딩 요구 ~4.5GB. 메모리 확보 후 `backtest_tev1.py` 재실행 필요(쓰기 가드가 11-13 검증 이력을 보호). 재감사 전까지 v2 수치는 동결 입력에 대한 산식 실측이며 advisory — 게이트 G4 미충족 상태의 성능 주장 금지 유지.
- 계수값(0.75/0.5)은 사용자 승인 하 구현된 **잠정값** — QA recheck 2026-12-07에서 조정 가능. 조정 시 `SCORING_VERSION` 재상향 및 재감사 필수.
