# QA 통보 — CROSS_VERIFIED 승격 배선 구현 완료, SCORING_VERSION v3 상향 결정 요청 (2026-12-10)

작성 트랙: LLM 분석·경보 산식(역할 3) · 브랜치: `qwen/llm-cross-verified-wiring-20261210` (기준 `origin/main` `f23ba20`)
수신: 검증·QA 세션(§10.4.7 해석 수위 소유) · 성격: **통보 + 결정 요청** (산식·계수·임계값 변경 없음)

## 1. 구현 요약 (12-07 설계안 P1~P6 그대로)

- `scripts/analysis/cross_verification_wiring.py`(신규): 권역별 승격 판정 — 신선도 72h(P1·P6), 물리/시장 채널 ≥1 포함 2채널(P2), 단방향 fail-closed(P3), REFUTED 사람검수 플래그(P4), provenance 기록(P5).
- `config/verification_region_map.json`(신규): Middle_East·China만 매핑 등재(현 matcher 커버리지). 미등재 5권역은 승격 불가. geo_country 단독 매핑 불안전(Belgium 실측) → 키워드 병용.
- `scripts/analysis/analyze_signal_gap.py`: **`--with-cross-verification` opt-in 플래그(기본 off)**. off 시 거동 완전 불변. on 시 승격 통과 권역만 `verification_state="CROSS_VERIFIED"` 전달, 결과 JSON에 `cross_verification` provenance 블록 추가.
- `tests/test_cross_verified_wiring.py`(신규): P1~P6 합성 입력 고정 **22항목 ALL PASS**. 기존 `tests/test_verification_gap_factor.py` **기대값 무변경 ALL PASS**(기본 off 불변 입증).

## 2. 실데이터 판정 (12-10 실측)

- `verification_latest.json` **2026-10-02자(66일 경과)** → 전 권역 `verification_output_stale` 차단. **오늘 승격 0건** — fail-closed 정상.
- 개통 효과(신선한 CROSS_VERIFIED 사건 존재 가정, 오프라인): Middle_East 생산 재현 61.2→69.7 복원(단계 경보 유지). Russia 등 미커버 권역 편향 잔존 — matcher 확장은 수집·분석 레인 협의 후속.
- 승격 실제 발동에는 GDELT 선택 수집(`--with-gdelt-cloud`, QU 안전상한) + maritime + local_opinions 최신 수집 선행 필요(P6 연쇄).

## 3. 결정 요청 사항 (QA)

| # | 안건 | 선택지 |
|---|---|---|
| 1 | **SCORING_VERSION v3 상향 시점** | (a) 플래그 on 첫 생산 실행 전 상향 (b) 승격 실제 발동 확인 후 상향 (c) v2 유지+preview 표기. 현 구현은 v2 유지(상향 안 함) |
| 2 | 매핑 테이블 범위 | Middle_East·China 등재 적정성, 미커버 5권역 확장 우선순위 |
| 3 | P2 물리/시장 채널 필수 규칙 | 정보환경 2채널 승격 허용 여부(현 설계: 불허) |
| 4 | 신선도 창 72h | DB freshness 임계와 정렬됨 — 조정 여부 |

## 4. 준수 확인

- 12-07 QA 결정(계수 0.75/0.5 유지·TWN-02 하향 수용) 이후 **새로운 재상향 근거 없음** — 계수 불변.
- 금지 항목 준수: 계수 테스트 기대값 무변경, 게이트 G4 미충족(Stage 1 잠금 0/7) 상태의 성능 표현 없음.
- v3 상향 승인 시: `SCORING_VERSION` 갱신 + 계수 테스트 기대값 명시 갱신 + 전체 재감사(RAM ≥6GB 체크리스트 절차).
