# cross_verify_events → CROSS_VERIFIED 개통 설계안 (2026-12-07)

작성 트랙: LLM 분석·경보 산식(역할 3) · 기준 tip: 메인 체크아웃 `d8a7b92` (early-warning-v2)
성격: **설계안 — 구현 없음**. 오늘 QA 재검토 결론 전 산식 변경 동결 준수. 구현은 QA 결론 + 컨트롤타워 승인 후.
선행 문서: `SIGNAL_GAP_WEIGHT_REVIEW_20261202.md` §4·§7, `SIGNAL_GAP_V2_IMPACT_ANALYSIS_20261203.md` §1·§4-3

## 1. 문제 — 생산 경로의 구조적 하향 편향

- `_provisional_verification_state`는 PARTIALLY_CONFIRMED(0.75)가 상한 — `cross_verify_events` 연동 전까지 CROSS_VERIFIED(1.0) 도달 불가.
- **실측 정정**: 기존 인용 `69.7→63.9`는 두 재현 입력 혼용(63.9는 근거 4건 재현, 그 v1 값은 72.3). 11-30 실제 Russia 행 입력(자료 70건·출처군 2·coverage 53.3 → 근거 2건)으로 정확 재현하면:
  - v1(계수 없음): **69.7** → v2 PARTIALLY_CONFIRMED: **61.2** (**-8.5점**, 단계 '경보' 유지)
  - CROSS_VERIFIED 승격 시: **69.7 완전 복원** (오프라인 실측, `scratch/sim_design_20261207.py`)
- 즉 편향은 실재하나 단계 역전은 없음(경보 유지). 승격 개통의 효과는 점수 복원 + 고경보 승격 경로의 정상화.

## 2. 현재 자산 구조 (읽기 전용 실측)

- `scripts/analysis/cross_verify_events.py`: **사건 단위** 교차검증. 독립 채널(maritime_chokepoint·freight_market·local_public_opinion·telegram_osint_public) **2개 이상 일치 → CROSS_VERIFIED**, 1개 → PARTIALLY_CONFIRMED, 0 → UNVERIFIED. 단일 출처 승격 금지 플래그 내장.
- 산출: `data/event_cross_verification/verification_latest.json` (+history). 필드: `verification_state`, `matched_channels`, `distinct_channel_count`, `geo_country`, `event_date`, `verified_at`, `source_url`, `is_partial_probe`.
- **실측 주의 2건**:
  1. 최신 산출물이 **2026-10-02자(66일 경과)** — 9건 CROSS_VERIFIED(Iran·Yemen·Saudi Arabia·Belgium 등)가 있어도 **신선도 게이트 없이 승격하면 안 됨**.
  2. `Belgium` 사건이 CROSS_VERIFIED로 분류됨 — 텍스트 키워드 기반 매칭이라 **geo_country 단독 매핑은 불안전**. 매핑은 사건 텍스트 컨텍스트 + 채널 조합으로 판단해야 함.

## 3. 설계 — 권역 승격 파이프라인 (제안)

### 3.1 권역 ↔ 컨텍스트 매핑 (설정 파일로 분리 제안)

| 생산 권역 | 승격 가능 컨텍스트(현재 matcher 커버리지) | 비고 |
|---|---|---|
| Middle_East | iran/hormuz, yemen/red sea/houthi, saudi/gulf | 현재 커버리지 내 유일하게 승격 가능한 권역 |
| China | taiwan/tsmc/taiwan strait | 대만 컨텍스트 사건이 China 권역 보도와 시간·주제 부합할 때만 |
| Russia / United_States_Policy_Tech / Latin_America_Mexico / Japan_EastAsia / Global_Trade_Investigative | **커버리지 없음 → 승격 불가** | 잠정 PARTIAL 유지. matcher 확장은 별도 후속(수집·분석 레인 협의) |

- 매핑 테이블은 하드코딩 대신 `config/` 하위 YAML 제안(예: `verification_region_map.yaml`) — 소스 레지스트리 규약과 정렬, QA가 매핑 범위 검토 가능.

### 3.2 승격 규칙 (전부 충족 시에만 PARTIAL → CROSS, fail-closed)

| ID | 규칙 | 근거 |
|---|---|---|
| P1 | **신선도**: `verified_at`·`event_date`가 분석 창(RSS 수집 영수증 창, 기본 72h — DB freshness 임계와 정렬) 이내 | 66일 된 산출물 실측. 오래된 부합은 현재 위험의 증거가 아님 |
| P2 | 매핑 사건 ≥1건이 `CROSS_VERIFIED` + `distinct_channel_count ≥ 2` + **물리/시장 채널(maritime_chokepoint 또는 freight_market) ≥1 포함** | 정보환경 채널 2개(여론+텔레그램)만으로는 서술 차이 증폭일 수 있음 — §5 '탐색적 지표' 제약의 행동적 보강 |
| P3 | **단방향 승격**: 부재(사건 없음·GDELT 부분 수집)는 강등 근거가 아님. 승격 실패 시 잠정 매핑 유지 | GDELT `complete=false` 부분 프로브 규약 |
| P4 | 매핑 사건에 `REFUTED` 존재 시 승격 금지 + `human_review` 플래그 (자동 강등도 금지) | 반박은 사람 판단 사안(§10.2) |
| P5 | **provenance 기록**: 결과 JSON에 `verification_source="cross_verify_events"`, `verified_event_ids`, `matched_channels`, `verified_at` 병기 | DB 증거 계약(`LLM_TO_DB_WRITER_FIELD_CONTRACT_20261123.md`) 추적성 |
| P6 | **입력 신선도 연쇄**: cross_verify 재실행에는 GDELT(`--with-gdelt-cloud` 선택 플래그·QU 안전상한 월 4,500/일 100) + maritime + local_opinions 최신 수집이 선행. 하나라도 창 밖이면 승격 스킵 | 기본 파이프라인에 GDELT 무단 추가 금지 규약 유지 |

### 3.3 연동 지점 (구현 시)

- `analyze_signal_gap.py`: `verification_latest.json` 읽기 전용 로드 → 권역별 승격 판정(P1~P6) → 통과 시 `calculate_alert_assessment(verification_state="CROSS_VERIFIED")`, 실패 시 기존 `_provisional_verification_state` 유지.
- **산식 본문·계수·임계값 변경 없음** — 입력 배선 변경이나 채점 거동이 바뀌므로 `SCORING_VERSION` 표기 정책(v2 유지 vs v2.1 상향)은 QA 결정 사항으로 제안.
- 오프라인 검증: 승격 전후 재현(Russia류 61.2→69.7), 미커버 권역 무변화, 신선도 BLOCK 동작, REFUTED 플래그 — 단위 테스트 고정 후 라이브.

## 4. 효과와 한계 (오프라인 실측)

- Middle_East 승격 가정: 61.2→69.7 복원(단계 경보 유지). Russia·US 등 미커버 권역은 **편향 잔존** — 이 설계만으로 전면 해소되지 않음을 명시. matcher 커버리지 확장(러시아 제재·미 정책 채널 부합 규칙)은 수집·분석 레인 협의 후속 과제.
- 현재 데이터로는 승격 0건(신선도 BLOCK) — 개통 후에도 GDELT 선택 수집 실행 주기 확보가 전제.

## 5. 승인 절차

1. QA recheck(12-07) 결론에서 P1~P6 규칙·매핑 테이블·버전 표기 정책 검토.
2. 컨트롤타워 승인 → 구현(분석 레인) + 단위 테스트 → 라이브 재채점은 `TEV1_REAUDIT_V2_RESCORE_CHECKLIST_20261207.md` 절차.
3. G4 미충족 상태 유지 — 어떤 수치도 성능으로 보고 금지.
