# early-warning-v2 검증상태 괴리 계수 — 영향 범위 분석·검증안 (2026-12-03)

작성 트랙: Qwen Code 컨트롤타워(인수인계 3순위). 선행: `c93b7bd` 제안서(`docs/handoff/SIGNAL_GAP_WEIGHT_REVIEW_20261202.md`) → `7a0d64c` 구현(안 B, 사용자 승인 12-02).
성격: **영향 분석 + 단위 테스트 고정(characterization)**. 이번 라운드에서 산식·임계값은 일절 변경하지 않았다(§10.4.7).

## 1. 호출 지점 영향 맵 (grep 전수 실측)

| 호출 지점 | `verification_state` 전달 | 영향 |
|---|---|---|
| `scripts/analysis/analyze_signal_gap.py` L349·L389 (생산 경로) | `_provisional_verification_state(...)` — 공식≥1·독립≥1·근거≥2 → PARTIALLY_CONFIRMED(0.75), 그 외 UNVERIFIED(0.5) | **생산 점수 체계적 하향**(CROSS_VERIFIED는 `cross_verify_events` 연동 전까지 도달 불가). 11-30 실행 재현: 4권역 69.7→63.9, 단계는 '경보' 유지 |
| `scripts/validation/backtest_tev1.py` `compute_formula` L359 | 동결 사례의 `case["verification_state"]` (대문자 상수) | 동결 10건 재감사 시 UKR-02·TWN-01 고경보→경보(사람 revise 부합), TWN-02 경보→주의(부작용, QA recheck 12-07 대상) |
| `scripts/analysis/analyze_signals.py` L279 | 미전달 → None → 계수 1.0 | **하위 호환 무영향**. 애초에 independent_count=0이라 '확인 필요' 가드레일이 우선 |
| 대시보드 3종·`evidence_writer` | 소비만 함(산식 미연결) | 무영향. 단 DB에는 v1(`risk-signal-consensus-v1`, 10-27) 행과 v2 행이 혼재하게 되므로 `scoring_version` 표시 유지 필수 |

## 2. 동작 특성·발견 사항 (테스트로 고정됨)

- **R1 대소문자 구분**: `VERIFICATION_GAP_FACTORS.get(state, UNVERIFIED)` — 소문자/혼합 표기는 조용히 0.5 폴백. 현재 호출자는 모두 대문자라 실해는 없으나, 동결 데이터·외부 입력이 섞이면 암묵적 하향이 발생한다. **제안(구현 보류)**: 입력 정규화(`.strip().upper()`) — 산식 변경이므로 QA recheck 후 소유 트랙 승인 필요.
- **R2 비대칭 기본값**: 미지정(None)=1.0 vs 미등록값=0.5. "모름"(하위 호환)이 "틀린 값"보다 관대하다. 의도된 호환 설계이나 QA가 계수 검토 시 함께 볼 것.
- **R3 잠정값**: 0.75/0.5는 사용자 승인 하 잠정값·민감도 분석 미실시. `tests/test_verification_gap_factor.py`가 현재 값을 고정하므로 **계수 조정 시 테스트 기대값 갱신 + SCORING_VERSION 재상향이 강제**된다(변경 추적 장치).
- **R4 가드레일 우선**: 근거 부족 시 계수와 무관하게 '확인 필요' — 회귀 없음(테스트 [7]).

## 3. 당일 DB 점검 실측 (인수인계 3순위 수행 결과)

- `docker compose up -d`: worktree 프로젝트에서는 기존 `intl_postgres` 컨테이너명과 충돌 → **기존 컨테이너(healthy, pgvector/pgvector:0.8.0-pg16) 재사용**. worktree에 `.env` 부재(복사도 차단) → 점검은 메인 체크아웃에서 읽기 전용 실행(코드 동일 tip `e9d1c6e`, 파일 무변경).
- `check_evidence_layer.py` (backend=**postgres**): 공식 뷰 4종 fixture 노출 0건, 드리프트 없음. **warnings 3건(exit 1)**:
  1. 최신 운영 run이 876.6시간 전(임계 72h) — v2 재채점 미실행의 직접 증거
  2. 라이브 fixture 정의와 저장소 정의 불일치(scores 9 vs 4, config_hash 상이) — fixture 분리·재정의 승인 대기 건과 동일 뿌리
  3. `issue_key` 표기 충돌(`Taiwan_Strait` vs `taiwan_strait`) — 경보↔검수 JOIN 파손 위험, 정규화 필요(별도 과제)
- `tests/test_evidence_writer_e2e.py`: **ALL PASS (postgres·mysql 각 21항목)**, 스크래치 DB 생성→삭제 완료, 운영 DB 무변경. 참고: MySQL 스크래치에서 `cross_verified_events`·`maritime_chokepoint_signals` 뷰 생성 경고 2건(스크래치 DDL에 해당 테이블 부재 — 비차단, e2e 범위 밖 뷰).

## 4. 남은 검증 절차 (제안 — 실행 조건 명시)

1. **QA recheck(2026-12-07)**: 계수 0.75/0.5·TWN-02 부작용·R1/R2 검토 → 조정 시 v3 상향+재감사.
2. RAM ≥6GB 확보 후: tev1 라이브 재감사(`backtest_tev1.py`) + v2 재채점 → 공식 뷰 갱신 → 대시보드 재생성(대시보드 레인은 ANTIGRAVITY 관할 확인 후).
3. `cross_verify_events` 연동으로 CROSS_VERIFIED 실제 부여 경로 개통(후속 과제, 생산 점수 하향 편향 해소).
4. fixture 정의 정합·`issue_key` 정규화는 DB 레인 별도 과제로 이관 제안.

게이트 G4 미충족 상태 유지 — 어떤 수치도 성능으로 보고하지 않는다.
