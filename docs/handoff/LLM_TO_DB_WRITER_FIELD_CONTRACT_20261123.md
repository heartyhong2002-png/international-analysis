# LLM/산식 출력 → evidence_writer 입력 계약 (Session 3 → Session 4)

작성일: 2026-11-23 · 작성 트랙: LLM 분석·경보 산식(역할 3) · 수신 트랙: DB·검증 저장소(역할 4)
대상 인터페이스: `scripts/db/evidence_writer.py::ScoringRunPayload` (`payload_from_dict` / `validate_payload`)
기준 구현: `scripts/validation/backtest_tev1.py` (gate `backtest-gate-v1`), `scripts/analysis/analyze_signal_gap.py` (`early-warning-v1` / `3-tier-canonical-pivot-v1`)

이 문서는 산출 측면의 발행 명세다. DDL·뷰·enum 확장 여부의 판단 권한은 세션 4에 있다.

> **2026-12-02 주**: 메인 체크아웃 `ee1fd5e`(qwen/db-evidence-contract-20261130 병합)부터 증거 계층은 **PostgreSQL-first(MySQL fallback)**로 전환됐다. 본 계약의 필드 매핑은 `evidence_writer.py` dataclass 기준이며, PostgreSQL 적재 경로와의 필드 정합은 세션 4가 재확인한다.

## 1. 발행원 (LLM 세션이 만드는 것)

| 산출물 | 경로 | 단위 |
|---|---|---|
| 신호 괴리 3-Tier 분석 | `data/signal_gap/signal_gap_analysis.json` | 권역(region)별 1행 |
| 결정론 산식 평가 | 위 JSON의 `**assessment` 내장 (`scoring_version` 포함) | 권역별 1행 |
| tev1 동결 백테스트 감사 | `data/tev1_backtest_results.json` | case별 1행 (감사 전용) |
| 다자간 검증단 감사 | `data/validation/multi_judge_audit_latest.json` | alert별 1행 |

권역행 키: `issue_key = "SG-<Region>"` (예: `SG-Russia`) — Stage 1 검수 시트의 `alert_id`와 동일 규칙.

## 2. ScoringRunPayload 상위 필드

| payload 필드 | 값 원천 | 규칙 |
|---|---|---|
| `run_key` | `signal-gap-{YYYYMMDDHHmm}` (pipeline 실행 시각) | writer의 dup run_key 실패가 재실행 방지가드 |
| `scoring_version` | `analyze_signal_gap.SCORING_VERSION` = `early-warning-v1` | 산식 버전 변경 시에만 갱신 |
| `executed_at` | 해당 실행의 `analyzed_at` | ISO |
| `window_start/window_end` | 입력 CSV(`rss_signal_gap_latest.csv`) 수집 영수증 창 | 수집 세션 영수증에서 인용, 없으면 null |
| `status` | 전 권역 성공 `completed` / 부분 `partial` | LLM 호출 실패 권역은 해당 권역 행 누락으로 표현하지 말고 `partial`로 |
| `notes` | `pipeline_version` + 모델 체인 문자열 | `models_pipeline` 그대로 |

## 3. gaps[] ← 신호 괴리 스냅샷 (권역당 1행)

| SignalGapInput | 원천 | 규칙 |
|---|---|---|
| `issue_key` | `SG-<Region>` | |
| `snapshot_at` | `analyzed_at` | |
| `methodology_version` | `PIPELINE_VERSION` (`3-tier-canonical-pivot-v1`) | |
| `gap_score` | 산식 `signal_gap_score` | LLM `discrepancy_score` 원값이 아니라 **비교가능도 보정 후 산식값**을 사용. `discrepancy_score` 원값은 `scores[]`에 별도 metric으로 남긴다 |
| `evidence_coverage_pct` | 산식 `evidence_coverage` | |
| `source_diversity` | 산식 `source_diversity` | |
| `narrative_summary` | `narrative_differences_en` | 영어 공통 피벗만. 한국어 브리핑은 리포트 레이어용이라 payload에 넣지 않는다 |
| `official_score/independent_score/public_score/market_score` | **미산출** | null. 0·평균값 등으로 채워 추정치처럼 보이는 것 금지 |

## 4. scores[] ← 산식 구성요소 (권역당 복수 행, `signal_family="llm"`)

| metric_name | raw_value | weight | contribution_score | evidence_count | 품질 상태 |
|---|---|---|---|---|---|
| `signal_gap_score` | 산식 `signal_gap_score` | 0.40 | raw×w | len(`evidence_phrases`) | usable |
| `source_item_count` | 산식 `source_item_count` | — | — | — | usable |
| `coverage_score` | `evidence_coverage` | 0.20 | raw×w | — | usable |
| `consensus_agreement` | `consensus_agreement` | 0.15 | raw×w | — | **실운영 파이프라인은 합의도를 측정하지 않으므로 raw_value null + quality_status `missing`** (0점으로 채워 '합의 낮음'으로 해석되는 것 방지) |
| `llm_discrepancy_score_raw` | Stage 1 LLM `discrepancy_score` | — | — | — | usable (주관 원값 감사용) |

## 5. alerts[] ← 경보 이벤트 발행 규칙 (alert_events 열거형 준수)

`ALERT_LEVELS = {WATCH, WARNING, CRITICAL}` · `EVENT_TYPES = {raised, level_changed, resolved, superseded}`

| 산식 `alert_level` | alert_events 발행 | 대체 기록 |
|---|---|---|
| 관찰 (NORMAL) | 미발행 | 직전 active 이벤트가 있으면 `resolved` 전환 후보는 세션 4 판단 |
| 주의 (WATCH) | `alert_level=WATCH` | |
| 경보 (WARNING) | `alert_level=WARNING` | |
| 고경보 (CRITICAL) | `alert_level=CRITICAL` | |
| 확인 필요 (INSUFFICIENT_EVIDENCE) | **alert_events 미발행** | `validations[]`에 `audit_type="abstention"`, `verdict="insufficient_evidence"`, `rationale=alert_reason` 기록 |

- `triggered_at` = `analyzed_at`, `event_type` = `raised`, `decision_rationale` = 산식 `alert_reason` (단정 표현 없음), `requires_human_review` = 산식 `human_review_required`.
- **확인 필요→WATCH 매핑 금지** — enum에 없는 값을 임의 추가하지 말 것. ENUM 확장이 필요하면 세션 4 DDL 결정 사안이다.

## 6. alerts[].evidence[] ← 근거 행 (현 상태 결함 명시)

| EvidenceInput | 원천 | 상태 |
|---|---|---|
| `evidence_quote` | `evidence_phrases[i]` | 발행 가능 |
| `evidence_role` | `supporting` 기본 | |
| `source_url` | **권역 JSON에 없음** | ⛔ 결함 — 후속 과제 §8-1 |
| `source_table`/`source_record_key`/`content_hash` | **원시 레인과 링크 안 됨** | ⛔ 결함 |
| `observed_at` | 권역 `analyzed_at` (원시 발행 시각이 아님) | 근사치임을 notes에 표기 |

세션 4가 현 시점을 적재하면 근거 트레이스 뷰(`v_alert_evidence_trace`)가 URL 빈 행으로 채워진다. **URL 결함 해소 전에는 alerts.evidence를 빈 list로 적재**(writer도 이를 허용)할 것을 권고.

## 7. validations[] ← 감사·검수 판정 (append-only, 세션 6 데이터)

| 발행원 | audit_type | verdict 규칙 |
|---|---|---|
| `multi_judge_audit_latest.json` | `discrepancy_audit` | 사람 5항목 완료 전: `pending_review`. 완료 후 세션 6의 `human_final_*` 기준 확정 |
| `data/validation/pending_backtest_review_stage1.csv` 완료본 | `backtest_stage_review` | accept/revise/reject → 세션 6 라벨만 인용. **LLM 세션은 reviewer 열을 채우지 않는다** |
| `tev1_backtest_results.json` | **alert_events·scores 미적재** | 동결 합성 벤치마크. TEST-fixture 규약으로 성과 뷰 제외 유지. 게이트 `backtest-gate-v1` 미충족(10/10 G4 실패)이므로 `performance_claim_allowed=false` 상태의 수치는 어떤 뷰에도 정확도로 노출 금지 |

## 8. 미결·후속 (역할 3 소유)

1. **Stage 1 프롬프트에 인용구별 `source_url`/`raw_ref` 출력 추가** — 수집 레인 원시 행의 URL을 qwen2.5 추출 결과로 보존해야 evidence 트레이스가 완성된다. (Ollama 재실행 필요 — 2026-11-23 기준 자유 RAM 약 1.0GB로 tev1/qwen 로딩 불가, 메모리 확보 후 재시도)
2. `consensus_agreement` 실측 경로 부재: 3-Tier 파이프라인은 합의도를 산출하지 않는다. `verify_model_consensus.py` 계열과 산식의 합의 입력 연결 여부 결정 필요(세션 4와 공동).
3. 게이트 G4 반영 절차: 세션 6 Stage 1 잠금 완료 시 `backtest_tev1.py::CASES[].review_provenance`에 reviewer_id/reviewed_at/review_channel 반영은 **컨트롤타워가 QA 완료본에서 옮겨 쓴 뒤** 게이트 재평가(`--check-gate`).
4. 백테스트 URL 1건(http://en.people.cn/, BT-2026-USCN-02) https 검증 대기 — 동결 입력이라 임의 수정하지 않았고 G2가 실패로 기록 중.

## 9. 금지 재확인

- REPLACE/UPDATE로 기존 scoring_runs·audit 이력 갱신 금지 (writer 규약)
- `null`→0·평균 대체 금지, TEST fixture의 운영 성과 집계 금지
- 게이트 미충족 백테스트 수치(일치 5/불일치 5)를 Human acceptance·정확도로 보고 금지
