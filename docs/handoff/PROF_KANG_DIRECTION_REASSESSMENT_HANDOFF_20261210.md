# [컨트롤타워 인수인계] 2026-12-10 강송희 교수님 피드백 기반 프로젝트 방향성 재검토

- **작성 세션**: Antigravity (강송희 교수님 프로젝트 전담 세션)
- **수신 대상**: Control Tower (Qwen Code / 통합 컨트롤타워)
- **작성 일자**: 2026-12-10
- **Git 상태**: 로컬 전용 저장 (사용자 요청에 따라 **GitHub 커밋 및 푸시 미실시**)

---

## 1. 인수인계 배경 및 사용자 의사결정

1. **강송희 교수님 피드백 수신 (2026-12-10)**:
   - 첨부 자료: 안광섭 교수(INLEVEL9 제382호, 2026-12-09), *"버블 앞의 불꽃과 불꽃 뒤의 버블은 달라요 — BofA가 '관심'으로 버블을 읽은 차트 세 장, 요약보다 좁게 읽어야 해요"*
   - 교수님 코멘트:
     > *"조기 경보 시스템의 의미를 생각해보는데 도움이 되기 바란다. BoA가 상당한 삽질을 했는데 안광섭 교수가 생각한 의미로 확장되려면 갈길이 멀구나"*
   - 상세 정리 파일: `prof_kang_project/feedbacks/20261210_bofa_early_warning_feedback.md`
2. **사용자(홍준기) 판단**:
   - 당장 진행현황 보고서를 작성하기보다, **본 프로젝트(`international-analysis`)의 조기경보 방향성과 의미를 근본적으로 다시 점검할 필요가 있다**고 판단함.
   - 현 시점까지의 로컬 작업 내역을 동기화하고, 컨트롤타워에 방향성 재검토 및 후속 트랙 조율을 인수인계함.

---

## 2. 조기경보 시스템 방향성 재검토 핵심 논점 (컨트롤타워 검토 사항)

교수님이 지적하신 BofA 사례의 한계는 현재 우리 조기경보 파이프라인·검증 체계(`VALIDATION_PLAN.md`, `alert_events`, `cross_verified_events`, `rule_vs_judge_kpi`)가 반드시 점검해야 할 5가지 핵심 질문과 직결됩니다.

1. **확률의 방향과 '분모'의 명확화 (Recall vs Precision & Base Rate)**
   - BofA는 $P(\text{신호} \mid \text{위기}) = 57\%$ (재현율)만 강조하고, 기저율(Base Rate)을 반영한 **$P(\text{위기} \mid \text{신호})$ (정밀도: 4~11%)**를 제시하지 못함.
   - **검토 필요**: 우리 시스템에서 `alert_events` / `Alert Level`이 발령되었을 때, 실제로 공급망·지정학·금융 프록시 이상으로 이어진 비율(Precision)과 오경보율(FPR)을 분모 기준으로 산출할 수 있는 구조인지 재점검.
2. **경보 점등 비율(Alert Rate)과 경보 피로도**
   - BofA의 감시 경보는 63개월 중 약 28개월(약 45%) 동안 켜져 있어 희소성과 실무 가치가 훼손됨.
   - **검토 필요**: 현재 우리 시스템의 경보 발령 빈도가 과도하지 않은지, 단일 출처 신호와 `cross_verified_events`(다중 출처 교차검증) 간 임계값 설계가 적절한지 점검.
3. **임계값(Threshold)의 표본 외 검증 (Out-of-sample Validation)**
   - BofA의 `0.15` 기준값처럼 사후적으로 가장 잘 갈리는 지점을 고른(In-sample overfitting) 임계값은 실전 성능이 급락함.
   - **검토 필요**: `signal_gap` 가중치 및 경보 임계값 설정 시 시계열 분할(Out-of-sample) 검증 적용 여부.
4. **고유 특성(Baseline 변동성)과 일시적 충격의 분리**
   - BofA Exhibit 40에서 '원래 관심이 잘 붙는 종목'의 고유 특성과 '기억/충격' 효과가 혼재됨.
   - **검토 필요**: 국가·해협·품목별 평소 노이즈 수준(Baseline) 대비 상대적 급증(예: Z-score 등)을 분리해 평가하고 있는지.
5. **표본 수·오차 범위·한계의 투명한 명시**
   - 대시보드 및 검증 리포트(`EXPERT_VALIDATION_REPORT.md` 등)에서 표본 수($N$), 신뢰구간, 미탐·오탐 사례를 숨기지 않고 의사결정자에게 노출하는지.

---

## 3. 현재 로컬 워킹트리 및 동기화 현황 (2026-12-10 기준)

- **HEAD / `origin/main` tip**: `f23ba20` (`docs(validation): commit 2026-12-10 critic-ablation closure outputs...`) — 원격과 일치
- **로컬 미커밋 변경 및 신규 파일** (**GitHub 푸시 금지 상태 유지**):
  - `prof_kang_project/feedbacks/20261210_bofa_early_warning_feedback.md` (신규 — 교수님 피드백 및 BofA 비평 분석)
  - `prof_kang_project/README.md` (수정 — Action Item #3 추가)
  - `docs/handoff/PROF_KANG_DIRECTION_REASSESSMENT_HANDOFF_20261210.md` (신규 — 본 인수인계서)
  - `AGENT_SYNC.md` (수정 — 본 인수인계 기록 추가)
  - *(기존 로컬 미커밋)* `scripts/automation/preprocess_signals.py`, `scripts/pipeline/bridge_preprocess_lanes.py`, `data/automation/*` 6종, `준기에게.md`

---

## 4. 컨트롤타워 권장 후속 액션

1. **방향성 재정의 세션 조율**:
   - "단순 위험 신호 나열/요약"을 넘어, **기저율·정밀도(Precision)·경보 점등비율(Alert Rate) 기반의 감사 가능한 조기경보**로 핵심 가치 제안을 재정립할 것인지 사용자와 방향 확정.
2. **검증·전처리 트랙 점검 지시**:
   - 기존 미커밋 전처리 변경분(`preprocess_signals.py`, `bridge_preprocess_lanes.py`, `data/automation/*`)의 소유 세션 확인 및 정리.
   - `VALIDATION_PLAN.md` 및 `data/false_alarm_missed_signal_log.csv`에 '분모 검증(Precision/Alert Rate)' KPI 연결 검토.
3. **GitHub 동기화 보류**:
   - 사용자가 방향성 재검토 후 별도 커밋/푸시를 지시할 때까지 원격 저장소 반영은 보류.
