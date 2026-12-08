# 국제정세 조기경보 시스템 전문가·커뮤니티 이중 검증 보고서

- **작성일**: 2026-12-03
- **대상**: 지도교수님 · 연구실 대학원생 (1차 내부 전문가 검수) 및 Bluesky 공개 전문가/커뮤니티 (2차 외부 피드백)
- **검증 원칙 (`VALIDATION_PLAN.md`)**: 본 시스템은 미래 사건 발생 여부를 예측하는 도구가 아니라, **특정 시점 공개 원문을 과장·왜곡 없이 출처·근거 문장·경보 수위에 연결했는지**를 감사하는 조기경보 프로토타입입니다. AI 다수결·자동 승인(`auto_accept`)은 전면 금지되며 최종 권위는 결정론적 산식 가드레일과 사람 검수에 있습니다.

---

## 1. 모델 및 검증 역할 분리 아키텍처

번역·요약 생성 모델이 자신의 출력을 스스로 채점하는 편향(Self-Grading)을 원천 차단하기 위해, 생성 트랙과 검증 트랙의 모델 계열을 완전히 분리했습니다.

| 계층 | 구성 요소 / 모델 | 담당 역할 | 격리·가드레일 원칙 |
| :--- | :--- | :--- | :--- |
| **생성·번역 트랙** | `qwen2.5:7b` · `exaone3.5:7.8b` · `llama3.1:8b` | 다국어 원문 팩트 추출, 한국어 브리핑, 영문 정제 | 검증단 참여 금지 (생성 전용) |
| **결정론적 가드레일** | `calculate_alert_assessment()` | 출처 수·다양성·근거 커버리지·신호 괴리 기반 공식 경보 산출 | LLM 자의적 판단 제어 |
| **독립 배심원 1 (단계)** | `tev1:latest` | 요약 신호 기반 5단계 경보 수위 독립 판정 | 산식 단계·타 모델 출력 비공개 |
| **독립 배심원 2 (사실)** | `gemma2:9b` | `evidence_phrases` 원문 대조 (claim 단위 사실성 감사) | 빈 근거 시 `unverifiable_source_missing` |
| **독립 배심원 3 (논리)** | `nemotron-3-nano:4b` | 사실→경보 추론의 과잉 해석·인과 비약 반박 | 타 모델 출력 비공개 |
| **재판관 (종합 초안)** | `mistral:7b` *(보조 판결관)* | 배심원 3종 판정 + Trigger(`T1~T8`) 종합, 한국어 쟁점 요약 | **최종 확정권 없음** (`auto_accept=false`) |
| **인간 검증 Track 1** | **지도교수님 · 연구실 대학원생** | 블라인드 5항목 검수 + 도메인 전문 판단(`domain_review_needed`) | Stage 1 잠금 후 Stage 2 AI 결과 대조 |
| **인간 검증 Track 2** | **Bluesky 공개 전문가·이용자** | 검수 완료 브리프 게시 후 댓글·반례 수집·전처리·보정 | 전문가 대체물 아님 (보조 교차 신호로 분리) |

> **외부 API 전송 한계 고지**: 기본 감사 파이프라인은 로컬 Ollama 모델만 사용하지만, `--nim-escalate` 옵션으로 2차 심층 감사를 실행할 경우 프롬프트(권역 요약 및 근거 문장)가 **외부 API(NVIDIA NIM)**로 전송됩니다. 비공개·민감 원문을 다룰 때는 로컬 감사만 사용해야 합니다.

---

## 2. 연구실(교수님·대학원생) × Bluesky 이중 검증 운영 절차

1. **Step 1 — 연구실 내부 블라인드 검수 (Stage 1)**: 아래 **3장(블라인드 검수지)**에서 원문 근거와 산식 경보만 보고 5항목 및 도메인 전문 의견을 먼저 기록합니다. *(편향 방지를 위해 AI 배심원·재판관 의견은 부록으로 분리)*
2. **Step 2 — AI 검증단과 교차 대조 (Stage 2)**: Stage 1 기록을 잠근 뒤 **부록**의 AI 검증단 판정(`gemma2`, `nemotron`, `mistral` 등)을 열어 사람이 놓친 환각·논리 비약이 있는지 비교합니다.
3. **Step 3 — Bluesky 외부 피드백 연계 (확장 트랙)**: 연구실 1차 검수를 통과한 분석 요약을 Bluesky에 게시해 외부 연구자·현업자의 댓글/반론을 수집하고, 스팸 필터링·근거 추출 전처리를 거쳐 최종 브리프 수정에 반영합니다.

---

## 3. [Stage 1] 연구실 전문가 블라인드 검수지 (총 7개 권역)

> **검수 안내**: 국제정치의 미래를 맞히는 것이 아니라, **(1) 제시된 근거 문장이 요약을 실제로 뒷받침하는지**, **(2) 경보 수위가 과장되지 않았는지**, **(3) 군사·외교적 의도나 현지 맥락 등 도메인 전문가 해석이 추가로 필요한지**를 표시해 주세요.

### 3.1. `Latin_America_Mexico` (`SG-Latin_America_Mexico`)

- **분석 시각**: `2026-11-30 15:47:47`
- **산식 1차 경보**: `확인 필요` (`INSUFFICIENT_EVIDENCE`) | **위험 점수**: `29.0`
- **수집 메타**: 출처 `86`건 · 출처 다양성 `1` · 근거 커버리지 `20.0%`
- **한국어 헤드라인**: [Latin_America_Mexico] 비교 신호 부족 — 추가 수집 및 확인 필요
- **한국어 브리핑**: 공식 발표 또는 독립 언론 측의 지정학·경제 비교 기사가 부족하여 경보 산정을 보류합니다.
- **산식 사유**: 공식·독립 신호의 비교 근거 또는 근거 문장이 부족해 경보 단계 판단을 보류함
- **제시된 근거 문장 (`evidence_phrases`)**:
(제시된 원문 근거 문장 없음 — 근거 부족 / 확인 필요 대상)

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.2. `Japan_EastAsia` (`SG-Japan_EastAsia`)

- **분석 시각**: `2026-11-30 15:47:47`
- **산식 1차 경보**: `확인 필요` (`INSUFFICIENT_EVIDENCE`) | **위험 점수**: `29.0`
- **수집 메타**: 출처 `50`건 · 출처 다양성 `1` · 근거 커버리지 `20.0%`
- **한국어 헤드라인**: [Japan_EastAsia] 비교 신호 부족 — 추가 수집 및 확인 필요
- **한국어 브리핑**: 공식 발표 또는 독립 언론 측의 지정학·경제 비교 기사가 부족하여 경보 산정을 보류합니다.
- **산식 사유**: 공식·독립 신호의 비교 근거 또는 근거 문장이 부족해 경보 단계 판단을 보류함
- **제시된 근거 문장 (`evidence_phrases`)**:
(제시된 원문 근거 문장 없음 — 근거 부족 / 확인 필요 대상)

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.3. `Global_Trade_Investigative` (`SG-Global_Trade_Investigative`)

- **분석 시각**: `2026-11-30 15:47:47`
- **산식 1차 경보**: `확인 필요` (`INSUFFICIENT_EVIDENCE`) | **위험 점수**: `29.0`
- **수집 메타**: 출처 `50`건 · 출처 다양성 `1` · 근거 커버리지 `20.0%`
- **한국어 헤드라인**: [Global_Trade_Investigative] 비교 신호 부족 — 추가 수집 및 확인 필요
- **한국어 브리핑**: 공식 발표 또는 독립 언론 측의 지정학·경제 비교 기사가 부족하여 경보 산정을 보류합니다.
- **산식 사유**: 공식·독립 신호의 비교 근거 또는 근거 문장이 부족해 경보 단계 판단을 보류함
- **제시된 근거 문장 (`evidence_phrases`)**:
(제시된 원문 근거 문장 없음 — 근거 부족 / 확인 필요 대상)

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.4. `Russia` (`SG-Russia`)

- **분석 시각**: `2026-11-30 15:51:43`
- **산식 1차 경보**: `경보` (`WARNING`) | **위험 점수**: `69.7`
- **수집 메타**: 출처 `70`건 · 출처 다양성 `2` · 근거 커버리지 `53.3%`
- **한국어 헤드라인**: 러시아 공식 발표와 독립 언론 간 보도 괴리로 인한 지정학적 위험 신호 상승
- **한국어 브리핑**: 관측된 위험 신호: 러시아 공식 매체는 긍정적인 AI 전략 업데이트와 경제 성장을 강조하는 반면, 독립 언론은 국내 연금 개혁과 전쟁 관련 인명 피해를 보도하며 괴리를 보입니다. 이로 인해 지정학적 리스크 신호가 상승하고 있습니다. 추적 관찰 필요: 한국 정부와 기업은 이러한 보도 프레임 괴리를 주의 깊게 모니터링하며, 러시아와의 공급망 안정성과 지정학적 변화에 따른 잠재적 영향을 점검해야 합니다. 특히, 경제적 협력 분야와 인적 교류의 위험 요소를 면밀히 분석해야 합니다.
- **산식 사유**: 신호 괴리와 자료량이 함께 높아 담당자 확인이 필요함
- **제시된 근거 문장 (`evidence_phrases`)**:
- `[E-01]` Putin proposes updating Russia’s national strategy for AI development through 2036: According to the Russian leader, it is not enough to simply develop cutting-edge solutions, it is also necessary to make sure that people and autonomous systems work together as harmoniously as possible
- `[E-02]` Украинская журналистка «Би-би-си» потеряла половину семьи. Ее отец, бабушка и дед погибли в Донбассе при наступлении России. Ее мать уверена, что их убили ВСУ. Она попыталась сама расследовать эту историю, но не смогла полностью опровергнуть эту версию

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.5. `China` (`SG-China`)

- **분석 시각**: `2026-11-30 15:52:10`
- **산식 1차 경보**: `경보` (`WARNING`) | **위험 점수**: `69.7`
- **수집 메타**: 출처 `137`건 · 출처 다양성 `2` · 근거 커버리지 `53.3%`
- **한국어 헤드라인**: 중국 공식 발표와 독립 언론 간의 지정학적 리스크 괴리 관측
- **한국어 브리핑**: 중국의 공식 매체는 주로 국제 관계 이슈, 특히 터키와 이스라엘 간의 분쟁 및 일본의 정치 변화에 초점을 맞추고 있는 반면, 독립 언론은 내부 정치 조사와 영토 분쟁에 더 집중하고 있어 보도 프레임에 괴리가 나타납니다. 이는 중국 내부의 정치적 불안정성과 외부 지정학적 긴장이 동시에 공급망에 잠재적인 영향을 미칠 수 있음을 시사합니다. 따라서 정부와 기업은 이러한 다양한 위험 신호를 추적 관찰하며, 공급망의 유연성과 대응 전략을 점검하는 것이 필요합니다.
- **산식 사유**: 신호 괴리와 자료량이 함께 높아 담당자 확인이 필요함
- **제시된 근거 문장 (`evidence_phrases`)**:
- `[E-01]` Turkey said Wednesday Israel's new announcements of settlement construction is provocative despite international warnings, a Turkish official statement said.
- `[E-02]` China investigates Shanghai party chief, raising questions over Xi’s succession plans.

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.6. `Middle_East` (`SG-Middle_East`)

- **분석 시각**: `2026-11-30 15:52:38`
- **산식 1차 경보**: `경보` (`WARNING`) | **위험 점수**: `69.7`
- **수집 메타**: 출처 `40`건 · 출처 다양성 `2` · 근거 커버리지 `53.3%`
- **한국어 헤드라인**: 중동 권역, 공식 보도와 독립 언론 간 군사 및 사회 이슈 괴리 관측
- **한국어 브리핑**: 중동 권역에서 공식 매체는 이란의 군사적 위상과 중국과의 경제 협력을 강조하는 반면, 독립 언론은 지정학적 긴장과 사회 문제, 특히 가자 지구의 정신 건강 문제와 여성에 대한 폭력을 집중적으로 다루고 있습니다. 이 괴리는 관측된 위험 신호를 반영하며, 공급망 관리 측면에서는 중동 지역의 불안정성 증가에 따른 원자재 가격 변동과 물류 차질 가능성을 추적 관찰해야 합니다. 한국 정부와 기업은 이러한 지정학적 리스크를 고려하여 지역 내 공급망 안정성과 대응 전략을 점검할 필요가 있습니다.
- **산식 사유**: 신호 괴리와 자료량이 함께 높아 담당자 확인이 필요함
- **제시된 근거 문장 (`evidence_phrases`)**:
- `[E-01]` Iran is neither afraid of war nor willing to ignore its national dignity at the negotiating table, Deputy Parliament Speaker Hamidreza Haji Babaei said on Wednesday, stressing that the country would respond decisively to any aggression.
- `[E-02]` 43 محاولة انتحار في 90 يوماً بين الغزيّات نتيجة العنف الجنسي والنفسي: كيف تواجه نساء غزة عنفاً متعدد الأشكال؟ (43 attempts at suicide in 90 days among Gaza women due to sexual and psychological violence: how do Gaza women face multiple forms of violence?)

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

### 3.7. `United_States_Policy_Tech` (`SG-United_States_Policy_Tech`)

- **분석 시각**: `2026-11-30 15:53:04`
- **산식 1차 경보**: `경보` (`WARNING`) | **위험 점수**: `69.7`
- **수집 메타**: 출처 `60`건 · 출처 다양성 `2` · 근거 커버리지 `53.3%`
- **한국어 헤드라인**: 미국 정책 기술 권역: 공식 보도와 독립 언론 간 지정학적 위험 신호 괴리 관측
- **한국어 브리핑**: 관측된 위험 신호에 따르면, 미국 공식 매체는 주로 국내 행정 절차에 초점을 맞추고 있어 지정학적 및 경제적 리스크 신호가 제한적입니다. 반면 독립 언론은 기술 및 국가 안보 관련 입법 동향을 강조하여 보도 프레임에 괴리가 나타납니다. 이로 인해 추적 관찰이 필요하며, 한국 정부와 기업은 관련 기술 정책 변화와 공급망 영향을 점검해야 합니다. 특히, Nvidia와 관련된 중국 AI 칩 이슈는 지정학적 리스크와 공급망 불안정성을 높일 수 있는 요인으로 주목해야 합니다.
- **산식 사유**: 신호 괴리와 자료량이 함께 높아 담당자 확인이 필요함
- **제시된 근거 문장 (`evidence_phrases`)**:
- `[E-01]` STATEMENT OF CONSENT: U.S. PASSPORT ISSUANCE TO A CHILD - U.S. Department of State (.gov)
- `[E-02]` Capitol agenda: Congress vows to ‘put the screws’ to Huang: Members in both parties spent Monday vowing to grill newly reinstated Nvidia CEO Jensen Huang about an alleged Chinese AI chip smuggling scheme. - Independent/Exiled Media

| 검수 항목 | 선택지 (체크) | 비고 / 수정 의견 |
| :--- | :--- | :--- |
| 1) **경보 단계 적절성** | `[ ] accept`  `[ ] revise`  `[ ] reject` | |
| 2) **근거 문장 지원** | `[ ] supported`  `[ ] partial`  `[ ] unsupported` | |
| 3) **출처 품질** | `[ ] primary`  `[ ] reputable_secondary`  `[ ] unknown` | |
| 4) **해석 수위(비약 여부)** | `[ ] supported`  `[ ] overstated`  `[ ] insufficient` | |
| 5) **오류 유형** | `[ ] none` `[ ] evidence_gap` `[ ] overclaim` `[ ] false_alarm_candidate` | |
| 6) **도메인 전문 검토 필요** | `[ ] yes` *(외교의도·현지선전·공급망)*  `[ ] no` | |

---

## 4. Bluesky 외부 커뮤니티 피드백 연계 설계 (참고)

- **게시 단위**: Stage 1 검수를 거친 권역별 요약 카드 + 출처 링크 + 핵심 질문 1줄
- **수집·전처리**: 공개 API(`app.bsky.feed.getPostThread`)로 답글 수집 ➔ 봇·욕설·단순 감탄 필터링 ➔ 근거 링크 포함 반론/보강 의견만 추출
- **반영 원칙 (`VALIDATION_PLAN.md` §10.2)**: Bluesky 댓글은 **도메인 전문가 검토의 대체물이 아니며**, 연구실/전문가 검수표와 분리된 `external_feedback` 보조 지표로만 기록합니다.

---

## [부록 · Stage 2] AI 독립 검증단 실측 감사 결과 (Stage 1 검수 완료 후 대조용)

- **감사 생성 시각**: `2026-11-18T10:07:56.224357+00:00`
- **주의**: 아래 표는 사람 검수 Stage 1을 먼저 마친 뒤 대조용으로만 확인합니다.

| 권역 | 산식 | `tev1` (단계) | `gemma2` (근거) | Critic (논리) | Judge (권고) | Trigger Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `Latin_America_Mexico` | `INSUFFICIENT_EVIDENCE` | `INSUFFICIENT_EVIDENCE` | `unverifiable_source_missing` | `supported` | `reject_candidate` | `T2, T6` |
| `Japan_EastAsia` | `INSUFFICIENT_EVIDENCE` | `INSUFFICIENT_EVIDENCE` | `unverifiable_source_missing` | `supported` | `revise_candidate` | `T2, T6` |
| `Global_Trade_Investigative` | `INSUFFICIENT_EVIDENCE` | `INSUFFICIENT_EVIDENCE` | `unverifiable_source_missing` | `supported` | `revise_candidate` | `T2, T6` |
| `Russia` | `WARNING` | `WARNING` | `supported` | `overstated` | `revise_candidate` | `T4` |
| `China` | `WARNING` | `WARNING` | `partial` | `overstated` | `revise_candidate` | `T3, T4, T5` |
| `Middle_East` | `WARNING` | `WARNING` | `unsupported` | `overstated` | `revise_candidate` | `T2, T5` |
| `United_States_Policy_Tech` | `WARNING` | `WARNING` | `unsupported` | `overstated` | `revise_candidate` | `T2, T5` |
