# QA 의견: rule_vs_judge_kpi 불일치 2개 권역 심층 검토 (2026-12-10)

작성: 검증·QA(qa_single_01) · 기준: `data/validation/multi_judge_audit_latest.json`(generated_at 2026-12-10T04:54Z, f23ba20)
성격: **QA 의견 기록** — 사람 판정 대체 아님(§10.4.3 최종 권위는 사람), 성능 주장 아님(게이트 G4 미충족·§10.4.6 분모 0 유지).
KPI 실측: compared 7 · agreement 5 · disagreement 2 (Middle_East, United_States_Policy_Tech).

## 1. Middle_East — rule=accept_candidate vs judge=revise_candidate

실측 입력/출력:
- tev1=WARNING, gemma2 worst=supported(E-01·E-02 모두 supported, gap_type none), critic=supported(leap_type none)
- governance triggers=[T8](무작위 표본), needs_human_review=true
- NIM 2차 감사: status=ok, **verdict=overstated**
- 재판관 ruling_rationale: "Juror 2가 … 'unsupported'로 판단했습니다" 라고 인용

판단:
1. **재판관 판결 요지가 자기 입력과 불일치.** 프롬프트는 gemma `worst_verdict`를 직접 주입하며(`run_multi_judge_audit.py` L413), 이번 감사에서 전달된 값은 supported다. unsupported 인용은 현재 입력에 없는 판정 — 11-18 실행(당시 Middle_East gemma=unsupported) 패턴의 혼입 또는 환각 의심. 확정 전 프롬프트-출력 대조 감사 필요(VAL-20261210-05).
2. **NIM verdict가 거버넌스에 미반영.** NIM=overstated인데 트리거는 T8뿐이고 rule=accept_candidate. NIM 결과는 재판관 프롬프트에도 전달되지 않는다. §10.4.1에서 550B Ultra는 비판관 축의 2차 심층 감사므로, 축 최종 판정에 NIM을 포함하면 T4가 발동해 rule=revise_candidate가 된다(VAL-20261210-06, 소유 트랙 이관).
3. 결론: **어느 쪽도 완전히 근거에 부합하지 않다.** 규칙 측은 로컬 3심 출력과 정합하나 NIM overstated를 놓쳐 과소 트리거 가능성. 재판관 측 결론(revise=추가 확인)은 NIM과 방향이 부합하나 근거 진술이 입력과 어긋난다. T8 사람 검수에서 NIM 결과를 포함해 재판정할 것을 권고하며, 그 전까지 어느 권고도 확정으로 취급하지 않는다.

## 2. United_States_Policy_Tech — rule=accept_candidate vs judge=revise_candidate

실측 입력/출력:
- tev1=WARNING, gemma2 worst=supported(E-01·E-02 supported), critic=supported
- triggers=[] (all-pass, T8 미표본 — all-pass 2건 중 Middle_East가 표본되어 1/2=50%, §10.4.4 T8 비율 충족), NIM 미호출
- 재판관 ruling_rationale: 브리핑 요약체 서술 + "보도 프레임을 일치시키는 것" 권고. 패널 결함 인용 없음.

판단:
1. **규칙 롤업(accept_candidate)이 근거에 부합.** 3심 모두 supported이고 트리거가 없으면 규칙상 accept_candidate가 정상이며, 재판관의 revise는 어떤 감사 결함도 인용하지 않는다.
2. 재판관의 "보도 프레임 일치" 권고는 §5와 부적합 — 괴리는 출처 간 서술 차이(탐색적 신호)이지 교정·수렴 대상이 아니다. 판결 요지가 브리핑을 재서술한 것으로 보여 재판관 축의 narrative 충실도 점검 대상으로 기록한다.
3. 단, accept_candidate는 자동 승인이 아니다(auto_accept=false 유지, §10.4.4 "모두 괜찮아도 자동 accept 금지"). 본 의견은 KPI 대조용 후보 판정의 근거 정합성 평가이지 검수 완료가 아니다.

## 3. 이관·후속

- VAL-20261210-05: 재판관 판결 요지-입력 불일치(Middle_East) — 프롬프트-출력 대조 감사, scripts/validation 소유 트랙.
- VAL-20261210-06: NIM 2차 verdict의 트리거·롤업·재판관 프롬프트 반영 기준 명확화 — §10.4.4 T4 해석, 소유 트랙+컨트롤타워.
- Stage 1 사람 검수: **미착수**(human_blind_reviews.json 부재, 블라인드 시트는 11-13 스냅샷으로 stale, 보드에 랩 착수 기록 없음). 착수 시 12-10 감사 기준 시트 재추출(--export) 선행 필요. blocker 재보고.
