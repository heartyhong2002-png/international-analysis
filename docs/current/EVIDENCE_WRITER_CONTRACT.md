# 증거 계층 입력 계약 (evidence-contract-v1)

> 소유: DB·검증 저장소 세션. 구현: `scripts/db/evidence_writer.py`
> 상수: `EVIDENCE_CONTRACT_VERSION = "evidence-contract-v1"`
> 검증: `python scripts/db/evidence_writer.py --payload run.json --validate-only` (DB 접속 없음)
> 회귀: `python tests/test_evidence_contract.py`, `python tests/test_evidence_writer_e2e.py`
>
> 이 문서는 LLM·산식 결과와 사람 검수 판정이 MySQL 증거 계층으로 들어오는 **유일한
> 입구**를 정의한다. 수집기·분석·대시보드는 이 스키마를 직접 구현하지 않는다.

## 1. 범위와 불변 원칙

| 원칙 | 의미 |
| --- | --- |
| append-only | `REPLACE INTO`·`ON DUPLICATE KEY UPDATE` 금지. 기존 증거 행을 덮어쓰거나 지우지 않는다. |
| 한 트랜잭션 | `scoring_runs` + `risk_signal_scores` + `signal_gap_snapshots` + `alert_events` + `alert_event_evidence` + `alert_validation_audit`는 하나의 커밋 단위로 들어온다. 중간 실패는 전체 롤백. |
| 경보 판단의 단일 공급원 | `Alert Level`은 `alert_events`에 기록된 불변 이벤트다. 산식·LLM·뷰가 단계을 새로 계산하지 않는다. |
| 운영 ≠ 검증 | `TEST_*` 이슈·`test-fixture-v1`·`TEST-FIXTURE*` run·`fixture_review`는 공식 뷰에서 제외된다. fixture를 운영 성과로 보고하지 않는다. |
| 표현 한계 | `notes`·`decision_rationale`·`narrative_summary`에 예측·단정 표현("맞혔다", "환각 0%")을 쓰지 않는다. 탐색적 신호임을 밝힌다. |

## 2. 엔벨로프 (JSON payload)

`payload_from_dict()`가 받는 최상위 키는 `run_key, scoring_version, executed_at,
config_hash, window_start, window_end, status, notes, scores[], gaps[], alerts[],
validations[]`이며, **미등록 필드는 조용히 버려지지 않고 오류가 된다** (철자 오타가
"적재됐지만 빈 컬럼"으로 사라지는 사고 방지).

```jsonc
{
  "run_key": "RS-20261123090000-1f3c9a2b",   // CHAR(36) 필수, ^[A-Za-z0-9][A-Za-z0-9._:-]*$
  "scoring_version": "risk-signal-consensus-v1",
  "executed_at": "2026-11-23T09:00:00",      // naive UTC 또는 Z/±HH:MM 허용(UTC로 정규화)
  "window_start": "2026-11-22T09:00:00",
  "window_end": "2026-11-23T09:00:00",
  "status": "completed",                      // completed | failed | partial
  "config_hash": "<64자리 sha256 hex>",       // 'sha256:' 접두사 금지 — CHAR(64)에서 잘린다
  "notes": "Alert Level은 산식 결과를 매핑한 것이며 예측이 아니다.",
  "scores": [ /* §3 */ ],
  "gaps":   [ /* §4 */ ],
  "alerts": [ /* §5 */ ],
  "validations": [ /* §6 */ ]
}
```

`--emit-sample`이 위 구조의 통과하는 예시를 출력한다.

| 제약 | 이유 |
| --- | --- |
| `run_key` ≤ 36자 | `scoring_runs.run_key CHAR(36)`. 초과 시 MySQL이 조용히 자른다. |
| `config_hash` = bare 64-hex | `CHAR(64)`. `sha256:` 접두사를 붙이면 마지막 7자가 사라져 재현성이 깨진다. |
| `scoring_version` ≤ 100자 | `VARCHAR(100)`. |
| 같은 `run_key` 재실행 | **실패**(`EvidenceWriteError`). 이력은 append-only이므로 새 `run_key`를 쓴다. |

`issue_key`는 `^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$`를 따르고, **같은 주제를 서로 다른
표기로 쓰지 않는다** (§8). DB collation이 case-insensitive라 대소문자 차이는 우연히
조인되지만, `RSS_RUSSIA` / `Russia`처럼 표기 체계가 다르면 경보↔검수 연결이 조용히 끊긴다.

## 3. `scores[]` — 신호 구성요소 (`risk_signal_scores`)

같은 run 안에서 `(issue_key, signal_family, metric_name)`은 유일하다.

| 필드 | 규율 |
| --- | --- |
| `signal_family` | `official` / `independent` / `public` / `market` / `trade` / `llm` / `other` — **출처 계층**만 표현한다. |
| `metric_name` | 실제 측정값 이름 (`official_item_count`, `freight_spike`, `consensus_discrepancy` …). 산식 단계 값을 여기 넣지 않는다. |
| `raw_value` vs `normalized_score` vs `contribution_score` | 원시값 / 0~1 정규화 / `weight`를 곱한 기여도. `v_dashboard_current_alerts.risk_signal_score`는 `contribution_score` 합이다. |
| `quality_status` | `usable` 외 값은 `quality_flag_count`로 집계되어 대시보드에 데이터 품질 경고로 노출된다. |
| `observed_at` | 신호를 관측한 시각. `executed_at`(계산 시각)과 구분된다. |

## 4. `gaps[]` — 신호 괴리 스냅샷 (`signal_gap_snapshots`)

run당 이슈 1행(`UNIQUE(scoring_run_id, issue_key)`). `methodology_version`으로 산식
버전을 구분하고, `official/independent/public/market_score`는 **같은 시점** 값을 넣는다.
`gap_score`는 탐색적 지표이며 단독으로 Warning/Critical을 발동하지 않는다
(`VALIDATION_PLAN` §5).

## 5. `alerts[]` — 경보 이벤트 (`alert_events` + `alert_event_evidence`)

발령 어휘는 `WATCH | WARNING | CRITICAL` 3개뿐이다. 산식의 표시 단계는 아래로 매핑하며,
**매핑되지 않는 단계는 경보를 만들지 않는다**:

| 산식 표시(`calculate_alert_assessment`) | DB `alert_level` | `alert_events` 행 |
| --- | --- | --- |
| `관찰` / `NORMAL` | — | 만들지 않음 (점수·gap는 적재 가능) |
| `확인 필요` / `INSUFFICIENT_EVIDENCE` | — | 만들지 않음, 사람 검수 큐로 |
| `주의` | `WATCH` | O |
| `경보` | `WARNING` | O |
| `고경보` | `CRITICAL` | O |

근거 요건 (`VALIDATION_PLAN` §5 — 계약이 쓰기 전에 강제한다):

1. `alerts[].evidence`는 **1행 이상**. 근거 없는 경보는 reject.
2. 최소 1행이 `source_url`과 `evidence_quote`를 모두 갖는다.
3. `CRITICAL`은 서로 다른 `source_url` 2개 이상. 단일 출처는 WARNING 이하로 낮춘다
   (`PROJECT_CONTEXT`: 단일 출처만으로 Alert Level을 확정하지 않는다).
4. `requires_human_review`는 기본 `true`. 자동 승인은 존재하지 않는다.

`local_key`는 payload 안에서 이 경보를 부는 키다. 같은 이슈에 `raised`와
`level_changed`가 함께 들어오면 `issue_key`만으로는 검수 판정을 어느 이벤트에 걸어야
하는지 결정되지 않으므로, 복수 이벤트 payload에서는 `local_key`를 쓰고 `validations[].alert_local_key`
로 연결한다. 없으면 `issue_key`로 후방 호환되지만(그 경우 마지막/최신 이벤트에 연결됨),
그 모드는 권장하지 않는다.

`evidence[].risk_score_ref`는 `issue_key|signal_family|metric_name` 형식으로, 같은
payload의 `scores[]` 행을 반드시 가리켜야 한다(없으면 오류).

## 6. `validations[]` — 검수·백테스트 판정 (`alert_validation_audit`)

`verdict` 어휘: `confirmed | false_alarm | missed_signal | insufficient_evidence | pending_review`.

| 입력원 | `audit_type` | 적재 조건 |
| --- | --- | --- |
| 같은 run의 경보에 붙는 자동 큐잉 | `llm_scoring_pending_review` | payload `validations[]` |
| 과거 사례 백테스트 | `frozen_backtest` | `data/validation_backtest_log.csv` |
| 톤 검수(ADR-001) | `human_tone_review` | `data/review_log.csv` 중 `human_label` 완료 행 — **경보 QA가 아니라 잠정 판정**이며 rationale에 `provisional_tone_review_not_alert_qa=1`을 남긴다 |
| 사람 5항목 검수 완료 | `human_review` | §7의 완료 게이트 통과 행만 |
| 오탐·미탐 후보 | `error_candidate` | `data/false_alarm_missed_signal_log.csv` |
| TEST fixture | `fixture_review` | 공식 뷰에서 제외 |

`source_key`는 재적재 중복을 막는 멱등 키다. CSV 로더는
`human_review:<파일명>:<행ID>:<판정>`처럼 안정적으로 파생하고, payload에서 생략하면
`(issue_key, audit_type, verdict, reviewed_at, reviewer, rationale)`의 sha256으로
파생한다. `alert_validation_audit.source_key`가 없는 옛 DB에서는
`python scripts/db/evidence_writer.py --ensure-schema`로 추가하고, 없으면 로더는
필드 비교로 강등된 뒤 `idempotency=field_match`로 보고한다.

## 7. 사람 검수 완료 게이트 (`VALIDATION_PLAN` §10.4.7)

`pending_human_review.csv`·`data/validation/pending_blind_review_stage1.csv`는
**대기열이지 성과가 아니다.** 아래를 채운 행만 `alert_validation_audit`에 들어간다.

- `reviewer_decision` ∈ {`accept`, `revise`, `reject`}
- `evidence_quote_supported`, `source_quality`, `interpretation_assessment`, `error_type` 4항목 작성
- `reviewed_at` (없으면 `analyzed_at`을 쓰고 rationale에 `reviewed_at_from=analyzed_at` 기록)
- 시트에 `stage1_locked` 컬럼이 있으면 `true`인 행만. 컬럼 자체가 없으면
  `stage1_locked=not_tracked`로 남긴다(잠금을 속이지 않는다).

매핑: `accept → confirmed`, `revise → insufficient_evidence`, `reject → false_alarm`.
미충족 행은 스킵 개수로 보고한다 — `load_validation_audit.py`의 출력 예:

```
[pending] data/pending_human_review.csv rows=35 완료=0 §10.4.7_미충족=35 fixture=0
```

LLM 검증단(tev1/gemma2/nemotron/mistral)의 출력은 **여기에 넣지 않는다.** §10.4.1의
직교 축(단계/근거충실도/해석비약)은 `verdict` 어휘와 다른 차원이므로, mixed하면
"3모델 다수결로 Alert Level을 확정"한 것처럼 읽힌다. 감사 JSON은
`data/validation/multi_judge_audit_latest.json`에 파일로 남기고, DB 적재가 필요하면
별도 테이블 설계 제안 후 진행한다(§10.4.7 소유권: 모델 출력=LLM/QA 세션).

## 8. 생산자 매핑 (산식·LLM 결과 → payload)

`scripts/analysis/run_risk_scoring.py`(브랜치 `cursor/llm-scoring-pipeline-c1e8`)와
`data/signal_gap/signal_gap_analysis.json` 권역별 필드를 기준으로 한 매핑표.
**분석 스크립트 본문은 DB 세션이 수정하지 않는다.** 아래 채우기만 생산자 세션의 일이다.

| 산출 필드 | 목표 |
| --- | --- |
| `region` (JSON 키, 예 `Russia`) | `scores[].issue_key` / `alerts[].issue_key` — §2의 단일 표기 규칙 적용 |
| `risk_signal_score` | `scores[]`의 `contribution_score` 합 (개별 분해값을 `scores[]`로 넣어야 감사 가능) |
| `signal_gap_score`, `evidence_coverage`, `source_diversity` | `gaps[]`의 `gap_score`, `evidence_coverage_pct`, `source_diversity` |
| `source_item_count` 계통별 분해 | `scores[]` 1행/계통 (`signal_family` = official/independent/public/market, `metric_name` = `*_item_count`) |
| `consensus_agreement`, `discrepancy_score` | `scores[]` (`signal_family=llm`) |
| `alert_level`(표시) | §5 매핑 → `alerts[].alert_level`, 미매핑 단계는 이벤트 생성 금지 |
| `alert_reason`, `korean_briefing` | `alerts[].decision_rationale` (1문장, 예측 표현 금지) |
| `evidence_phrases[]` + 출처 URL | `alerts[].evidence[]`의 `evidence_quote` / `source_url` / `risk_score_ref` |
| `human_review_required` | `alerts[].requires_human_review` |
| `pipeline_version` / `scoring_version` | `scoring_version` (산식 버전), `notes`에 LLM 3-tier 버전 병기 |
| 설정 해시 | `config_hash` (bare sha256 64hex) |
| `review_log.csv` / `pending_*.csv` 완료 행 | `load_validation_audit.py --sources pending` 경유 (§7) |

## 9. 브랜치 간 계약 갈라짐 (2026-11-23 확정)

같은 DB에 두 writer API가 서로 다른 계약으로 존재했다.

| | 현재 브랜치 (`cursor/actions-light-collection`) | 미병합 (`cursor/llm-scoring-pipeline-c1e8`) |
| --- | --- | --- |
| 진입점 | `save_scoring_run(payload)`, `append_validation_audits(rows)` | `write_scoring_bundle(conn, bundle)`, `append_validation_judgments` |
| 커넥션 | writer가 자체 확보 | 호출자 소유 |
| 경보 참조 | `issue_key` (동일 이슈 복수 이벤트 시 마지막에 연결) | `local_key` |
| 멱등 | rationale 문자열 비교 | `source_key` UNIQUE |
| CSV 로더 | `load_validation_audit.py` | `load_validation_history.py` |
| 성과 | **유일한 실제 운영 run `RS-20261027143228-3f787bb6`을 생성** | — |

확정: **JSON 엔벨로프(§2)가 규격이고, API 이름은 그 규격의 구현체다.** 본 브랜치의
writer가 §5~§7 규칙(근거 요건, `local_key`, `source_key`, 36/64자 길이, 커밋 후 뷰
조회 실패 분리)을 흡수했다. 미병합 브랜치를 merge할 때의 최소 체크리스트:

1. `write_scoring_bundle` 호출 지점을 `save_scoring_run(payload_from_dict(...))`로 통일하되,
   커넥션 주입이 필요하면 `save_scoring_run(payload, connection=conn)`을 쓴다(이미 지원).
2. `load_validation_history.py`와 `load_validation_audit.py`는 한쪽으로 합친다
   (§7 완료 게이트는 `load_validation_audit.py`에 구현됨).
3. `db_connection.py`를 공용 접속 모듈로 쓸지 결정한다(현재 각자 `get_connection`).
4. `ensure_validation_source_key_column`의 DDL이 `build_database.py`에 들어 있으므로
   런타임 ALTER는 필요 없다.
5. merge 후 `tests/test_evidence_contract.py` + `tests/test_evidence_writer_e2e.py` +
   `scripts/db/check_evidence_layer.py` 3종이 녹색인지 확인.

## 10. 소비 규칙 (대시보드·Notion)

- 읽기는 공식 뷰 4개만: `v_dashboard_current_alerts`, `v_alert_evidence_trace`,
  `v_signal_gap_trend`, `v_alert_validation_summary`. 원천 테이블을 조합해 경보를
  재계산하지 않는다.
- 화면은 `v_dashboard_current_alerts.scored_at`을 "데이터 기준 시각"으로 반드시 노출한다.
  이 컬럼이 몇 주 전이면 Alert Level보다 먼저 그 사실을 표시한다.
- `v_alert_validation_summary`에서 KPI로 쓰는 행은 `official_kpi_eligible = 1`뿐이다.
  `audit_scope = 'advisory_history'`(경보 없이 들어온 백테스트·톤검수)는
  `alert_precision_pct` 분모에서 제외되며, `confirmed_count`만 보고하고 정밀도라 부르지 않는다.
- 뷰에 실제 운영 행이 있는지, fixture가 새는지, 스키마가 드리프트됐는지는
  `python scripts/db/check_evidence_layer.py` (--json) 가 출력하고 exit code로 알려준다.
