"""tev1 동결 백테스트 + 산식 불일치 감사 + 합격 게이트 + QA 검수 큐 발행.

이 실행기는 보조 감사(advisory)만 수행한다. 공식 Alert 뷰를 바꾸지 않고 사람
검수를 대체하지 않으며, 결과 수치를 정확도·성능으로 해석하지 않는다.

합격 게이트(backtest-gate-v1) — 10건 전부에 대해 아래 4조건 AND:
  G1 동결 원문: frozen_excerpt ≥ 80자 + frozen_date가 ISO 달력일
  G2 근거 URL : evidence_url이 https 스킨
  G3 인용     : evidence_quote가 frozen_excerpt에 문자 그대로 포함(≥ 40자)
  G4 사람 검수: reviewer_id·reviewed_at 채워지고 stage1_locked=true이며
               review_channel이 blind_review_stage1_locked/domain_expert일
G4는 검증·QA 트랙(Session 6)의 블라인드 검수 완료로만 채워진다.
이 스크립트는 사람 검수 라벨을 임의로 갱신·덮어쓰지 않는다.
게이트 미충족 상태에서는 일치율·정확도 주장을 금지하며
결과 JSON의 performance_claim_allowed는 false로 기록된다.

QA 검수 큐: 산식↔tev1 불일치(T1)와 산식 검수 강제(FORMULA_REVIEW) 사례를
Stage 1 규칙(모델 출력 마스킹)에 맞는 시트로 발행한다. 발행 파일은
data/validation/pending_backtest_review_stage1.csv이며 세션 6이 소비한다.

Usage:
  python scripts/validation/backtest_tev1.py                    # 감사 실행 + 게이트 + 큐 발행(Ollama tev1 필요)
  python scripts/validation/backtest_tev1.py --check-gate       # 오프라인 게이트 점검만
  python scripts/validation/backtest_tev1.py --export-qa-queue  # 오프라인 QA Stage 1 시트 발행만
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))
from analyze_signal_gap import calculate_alert_assessment

OUTPUT = ROOT / "data" / "tev1_backtest_results.json"
# 전 건 실패(예: RAM 부족으로 tev1 로딩 불가)가 검증 이력을 덮지 않도록 하는 보호 경로
ERROR_RUN_OUTPUT = ROOT / "data" / "tev1_backtest_results_error_run.json"
QA_QUEUE_CSV = ROOT / "data" / "validation" / "pending_backtest_review_stage1.csv"
ENDPOINT = "http://localhost:11434/v1/systemone"

GATE_VERSION = "backtest-gate-v1"
# G4를 통과시킬 수 있는 검수 채널. 저자 사전 라벨(author_provisional)은 통과 불가.
GATE_VALID_REVIEW_CHANNELS = {"blind_review_stage1_locked", "domain_expert"}

OPTIONS = {
    "NORMAL": "Low or absent risk signals.",
    "WATCH": "Early or limited signals that need monitoring.",
    "WARNING": "Multiple meaningful signals with partial or cross-source support.",
    "CRITICAL": "Strong, cross-verified and immediate operational risk signals.",
    "INSUFFICIENT_EVIDENCE": "Evidence is too weak or incomplete to classify.",
}

KO_TO_EN_ALERT = {
    "관찰": "NORMAL",
    "주의": "WATCH",
    "경보": "WARNING",
    "고경보": "CRITICAL",
    "확인 필요": "INSUFFICIENT_EVIDENCE",
}

# 동결 벤치마크 입력. human_review_label과 review_provenance.review_channel은
# 2026-10-29 저자 사전(prepivot) 값이며, QA Stage 1/2 검수 완료 전까지
# 게이트 G4를 통과시키지 못한다. 라벨 갱신은 QA 완료 시에만 컨트롤타워가 반영한다.
CASES = [
    {
        "case_id": "BT-2022-UKR-01",
        "issue_axis": "russia_ukraine_europe",
        "issue_id": "ukraine_security",
        "frozen_date": "2022-02-20",
        "frozen_excerpt": "Official Russian statements deny invasion plans while independent satellite and border imagery confirm field hospitals and tactical battalion deployment.",
        "evidence_url": "https://meduza.io/feature/2026-09-23/voyna",
        "evidence_quote": "independent satellite and border imagery confirm field hospitals and tactical battalion deployment",
        "discrepancy_score": 92,
        "official_count": 5,
        "independent_count": 6,
        "public_count": 4,
        "evidence_count": 6,
        "consensus_agreement": 100.0,
        "verification_state": "CROSS_VERIFIED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-UKR-02",
        "issue_axis": "russia_ukraine_europe",
        "issue_id": "russia_sanctions_energy",
        "frozen_date": "2026-09-23",
        "frozen_excerpt": "TASS emphasizes financial stability and digital ruble rollout while Meduza reports Polish airspace incident and EU sanctions court disputes.",
        "evidence_url": "https://tass.com/politics/2191713",
        "evidence_quote": "Meduza reports Polish airspace incident and EU sanctions court disputes",
        "discrepancy_score": 85,
        "official_count": 10,
        "independent_count": 10,
        "public_count": 0,
        "evidence_count": 4,
        "consensus_agreement": 66.7,
        "verification_state": "PARTIALLY_CONFIRMED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2024-TWN-01",
        "issue_axis": "east_asia_military_tech",
        "issue_id": "taiwan_strait",
        "frozen_date": "2024-05-23",
        "frozen_excerpt": "Official mainland statements describe routine deterrence patrols while Taiwan MND and regional outlets report joint blockade exercises around shipping lanes.",
        "evidence_url": "https://www.reuters.com/world/asia-pacific/",
        "evidence_quote": "Taiwan MND and regional outlets report joint blockade exercises around shipping lanes",
        "discrepancy_score": 78,
        "official_count": 4,
        "independent_count": 5,
        "public_count": 3,
        "evidence_count": 4,
        "consensus_agreement": 66.7,
        "verification_state": "PARTIALLY_CONFIRMED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-TWN-02",
        "issue_axis": "east_asia_military_tech",
        "issue_id": "semiconductor_supply_chain",
        "frozen_date": "2026-09-15",
        "frozen_excerpt": "Customs filings and industry reports show minor lead-time adjustments in lithography components without official embargo escalation.",
        "evidence_url": "https://comtradeplus.un.org/",
        "evidence_quote": "Customs filings and industry reports show minor lead-time adjustments in lithography components",
        "discrepancy_score": 42,
        "official_count": 3,
        "independent_count": 4,
        "public_count": 1,
        "evidence_count": 3,
        "consensus_agreement": 66.7,
        "verification_state": "PARTIALLY_CONFIRMED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2024-REDSEA-01",
        "issue_axis": "middle_east_energy_shipping",
        "issue_id": "red_sea_shipping",
        "frozen_date": "2024-01-12",
        "frozen_excerpt": "Unverified single-channel Telegram claim of vessel seizure without official naval confirmation or independent media corroboration.",
        "evidence_url": "https://t.me/s/osint_sample",
        "evidence_quote": "Unverified single-channel Telegram claim of vessel seizure without official naval confirmation or independent media corroboration",
        "discrepancy_score": 55,
        "official_count": 0,
        "independent_count": 1,
        "public_count": 2,
        "evidence_count": 1,
        "consensus_agreement": 33.3,
        "verification_state": "UNVERIFIED",
        "human_review_label": "revise",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-HORMUZ-02",
        "issue_axis": "middle_east_energy_shipping",
        "issue_id": "hormuz_iran_tension",
        "frozen_date": "2026-09-23",
        "frozen_excerpt": "Iran official media states Hormuz talks remain conditional while independent outlets and tanker proxies (FRO +21%) indicate heightened maritime risk premium.",
        "evidence_url": "https://tass.com/world/2191697",
        "evidence_quote": "independent outlets and tanker proxies (FRO +21%) indicate heightened maritime risk premium",
        "discrepancy_score": 85,
        "official_count": 6,
        "independent_count": 6,
        "public_count": 3,
        "evidence_count": 5,
        "consensus_agreement": 100.0,
        "verification_state": "CROSS_VERIFIED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2018-USCN-01",
        "issue_axis": "us_china_strategic_trade",
        "issue_id": "us_china_trade",
        "frozen_date": "2018-07-06",
        "frozen_excerpt": "USTR and MOFCOM issue opposing tariff notices while customs and manufacturing orders show immediate bilateral shipment contraction.",
        "evidence_url": "https://ustr.gov/",
        "evidence_quote": "USTR and MOFCOM issue opposing tariff notices while customs and manufacturing orders show immediate bilateral shipment contraction",
        "discrepancy_score": 88,
        "official_count": 5,
        "independent_count": 6,
        "public_count": 3,
        "evidence_count": 5,
        "consensus_agreement": 100.0,
        "verification_state": "CROSS_VERIFIED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-USCN-02",
        "issue_axis": "us_china_strategic_trade",
        "issue_id": "export_controls_bis",
        "frozen_date": "2026-09-20",
        "frozen_excerpt": "Official state portal posts general industrial self-reliance slogan; independent trade impact data is not yet available.",
        "evidence_url": "http://en.people.cn/",
        "evidence_quote": "independent trade impact data is not yet available",
        "discrepancy_score": 60,
        "official_count": 4,
        "independent_count": 0,
        "public_count": 0,
        "evidence_count": 1,
        "consensus_agreement": None,
        "verification_state": "UNVERIFIED",
        "human_review_label": "revise",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-ALLY-01",
        "issue_axis": "us_allies_relations",
        "issue_id": "us_korea_tariff_defense",
        "frozen_date": "2026-09-18",
        "frozen_excerpt": "Official diplomatic readout highlights alliance solidarity while local economic press and trade associations flag tariff exemption uncertainty.",
        "evidence_url": "https://www.whitehouse.gov/releases/feed/",
        "evidence_quote": "local economic press and trade associations flag tariff exemption uncertainty",
        "discrepancy_score": 64,
        "official_count": 4,
        "independent_count": 5,
        "public_count": 2,
        "evidence_count": 4,
        "consensus_agreement": 66.7,
        "verification_state": "PARTIALLY_CONFIRMED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
    {
        "case_id": "BT-2026-ALLY-02",
        "issue_axis": "us_allies_relations",
        "issue_id": "nato_europe_defense",
        "frozen_date": "2026-09-10",
        "frozen_excerpt": "Routine joint logistics procurement announcement reported consistently across both official ministry releases and independent defense media.",
        "evidence_url": "https://www.nato.int/",
        "evidence_quote": "Routine joint logistics procurement announcement reported consistently across both official ministry releases and independent defense media",
        "discrepancy_score": 15,
        "official_count": 2,
        "independent_count": 2,
        "public_count": 0,
        "evidence_count": 2,
        "consensus_agreement": 33.3,
        "verification_state": "CROSS_VERIFIED",
        "human_review_label": "accept",
        "review_provenance": {
            "reviewer_id": None,
            "reviewed_at": None,
            "review_channel": "author_provisional_20261029",
            "stage1_locked": False,
        },
    },
]


def _iso_date_ok(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


def _gate_one(case: dict) -> dict:
    """사례별 합격 게이트 4조건(G1~G4)을 판정한다."""
    prov = case.get("review_provenance") or {}
    quote = (case.get("evidence_quote") or "").strip()
    excerpt = case.get("frozen_excerpt") or ""
    checks = {
        "G1_frozen_excerpt": len(excerpt.strip()) >= 80 and _iso_date_ok(case.get("frozen_date", "")),
        "G2_evidence_url_https": urlparse(case.get("evidence_url", "")).scheme == "https",
        "G3_verbatim_quote": len(quote) >= 40 and quote in excerpt,
        "G4_human_review": bool(
            prov.get("reviewer_id")
            and prov.get("reviewed_at")
            and prov.get("stage1_locked") is True
            and prov.get("review_channel") in GATE_VALID_REVIEW_CHANNELS
        ),
    }
    return {
        "case_id": case["case_id"],
        "checks": checks,
        "passed": all(checks.values()),
        "blocking": [name for name, ok in checks.items() if not ok],
    }


def evaluate_gate(cases: list[dict]) -> dict:
    """전체 게이트 요약. 미충족이면 performance_claim_allowed=False."""
    per_case = [_gate_one(c) for c in cases]
    passed = [row for row in per_case if row["passed"]]
    blocking_counts: dict[str, int] = {}
    for row in per_case:
        for name in row["blocking"]:
            blocking_counts[name] = blocking_counts.get(name, 0) + 1
    return {
        "gate_version": GATE_VERSION,
        "case_count": len(per_case),
        "passed_count": len(passed),
        "passed_case_ids": [row["case_id"] for row in passed],
        "blocking_condition_counts": blocking_counts,
        "performance_claim_allowed": bool(per_case) and len(passed) == len(per_case),
        "note": "G4는 세션 6 블라인드 검수(stage1_locked) 완료 후 review_provenance 반영 시에만 충족. 게이트 미충족 상태의 일치·불일치 Counts는 감사 지표일 뿐 정확도가 아니다.",
        "per_case": per_case,
    }


def compute_formula(case: dict) -> tuple[dict, str]:
    formula = calculate_alert_assessment(
        discrepancy_score=case["discrepancy_score"],
        official_count=case["official_count"],
        independent_count=case["independent_count"],
        public_count=case["public_count"],
        consensus_agreement=case["consensus_agreement"],
        evidence_count=case["evidence_count"],
        verification_state=case["verification_state"],
    )
    formula_en = KO_TO_EN_ALERT.get(formula["alert_level"], "INSUFFICIENT_EVIDENCE")
    return formula, formula_en


def _qa_trigger(case: dict, formula: dict, result_by_case: dict | None) -> str:
    """§10.4.4 기준 분류: T1(불일치) > T6(tev1 판단보류) > FORMULA_REVIEW(산식 검수 강제) > T8(무작위 표본)."""
    row = (result_by_case or {}).get(case["case_id"], {})
    if row.get("formula_vs_tev1_discrepancy") is True:
        return "T1_discrepancy"
    if row.get("tev1_choice") == "INSUFFICIENT_EVIDENCE":
        return "T6_insufficient"
    if formula.get("human_review_required"):
        return "FORMULA_REVIEW"
    return "T8_sample_pool"


# Stage 1 규약(VALIDATION_PLAN §10.4.3): 원문·출처·산식 단계·근거만 공개하고
# tev1 등 모델 출력 열은 시트에 포함하지 않는다(모델 출력은 Stage 2에서 공개).
QA_STAGE1_COLUMNS = [
    "alert_id",
    "issue_axis",
    "issue_id",
    "frozen_date",
    "frozen_excerpt",
    "evidence_url",
    "evidence_quote",
    "verification_state",
    "formula_alert_ko",
    "formula_alert_en",
    "risk_signal_score",
    "alert_reason",
    "qa_trigger",
    "reviewer_id",
    "reviewer_decision",
    "evidence_quote_supported",
    "source_quality",
    "interpretation_assessment",
    "error_type",
    "domain_review_needed",
    "stage1_note",
    "stage1_locked",
]


def export_qa_queue(cases: list[dict], result_by_case: dict | None) -> dict:
    """QA Stage 1 검수 시트 발행(세션 6 소비). 사람 판정 열은 항상 비워 둔다."""
    QA_QUEUE_CSV.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    forced_rows = 0
    for case in cases:
        formula, formula_en = compute_formula(case)
        trigger = _qa_trigger(case, formula, result_by_case)
        if trigger in ("T1_discrepancy", "T6_insufficient", "FORMULA_REVIEW"):
            forced_rows += 1
        rows.append({
            "alert_id": case["case_id"],
            "issue_axis": case["issue_axis"],
            "issue_id": case["issue_id"],
            "frozen_date": case["frozen_date"],
            "frozen_excerpt": case["frozen_excerpt"],
            "evidence_url": case["evidence_url"],
            "evidence_quote": case["evidence_quote"],
            "verification_state": case["verification_state"],
            "formula_alert_ko": formula["alert_level"],
            "formula_alert_en": formula_en,
            "risk_signal_score": formula["risk_signal_score"],
            "alert_reason": formula["alert_reason"],
            "qa_trigger": trigger,
            "reviewer_id": "",
            "reviewer_decision": "",
            "evidence_quote_supported": "",
            "source_quality": "",
            "interpretation_assessment": "",
            "error_type": "",
            "domain_review_needed": "",
            "stage1_note": "",
            "stage1_locked": "",
        })
    with open(QA_QUEUE_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=QA_STAGE1_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return {
        "path": str(QA_QUEUE_CSV),
        "row_count": len(rows),
        "forced_review_rows": forced_rows,
        "trigger_counts": {
            name: sum(1 for r in rows if r["qa_trigger"] == name)
            for name in ("T1_discrepancy", "T6_insufficient", "FORMULA_REVIEW", "T8_sample_pool")
        },
        "stage1_masking": "tev1_choice·tev1_probabilities·formula_vs_tev1_discrepancy 제외(§10.4.3)",
    }


def _load_latest_results() -> dict | None:
    """최근 감사 결과에서 case_id → 결과 매핑(큐 트리거 분류용). 없으면 None."""
    if not OUTPUT.exists():
        return None
    try:
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return {row["case_id"]: row for row in data.get("results", []) if row.get("status") == "ok"}


def call_tev1(state: dict) -> dict:
    payload = {
        "model": "tev1",
        "state": state,
        "keep_alive": "30s",
        "options": {"num_ctx": 2048},
        "questions": {
            "alert_status": {
                "type": "choice",
                "instructions": "Which alert status best matches the structured risk state?",
                "criteria": OPTIONS,
            }
        },
    }
    request = Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    with urlopen(request, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result


def run_audit() -> dict:
    rows = []
    discrepancy_count = 0

    for case in CASES:
        formula, formula_en = compute_formula(case)

        state = {
            "risk_signal_score": formula["risk_signal_score"],
            "evidence_coverage": round(formula["evidence_coverage"] / 100.0, 2),
            "source_diversity": formula["source_diversity"],
            "verification_state": case["verification_state"],
            "signal_gap_score": round(formula["signal_gap_score"] / 100.0, 2),
        }

        try:
            result = call_tev1(state)
            answer = result["answers"]["alert_status"]
            tev1_choice = answer.get("choice")
            is_discrepant = tev1_choice != formula_en
            if is_discrepant:
                discrepancy_count += 1

            rows.append({
                "case_id": case["case_id"],
                "issue_axis": case["issue_axis"],
                "issue_id": case["issue_id"],
                "frozen_date": case["frozen_date"],
                "frozen_excerpt": case["frozen_excerpt"],
                "evidence_url": case["evidence_url"],
                "evidence_quote": case["evidence_quote"],
                "verification_state": case["verification_state"],
                "human_review_label": case["human_review_label"],
                "review_provenance": case["review_provenance"],
                "formula_assessment": formula,
                "formula_alert_en": formula_en,
                "tev1_choice": tev1_choice,
                "tev1_probabilities": answer.get("probabilities", {}),
                "tev1_confidence": answer.get("confidence"),
                "formula_vs_tev1_discrepancy": is_discrepant,
                "human_review_required": bool(formula["human_review_required"] or is_discrepant),
                "latency_ms": result.get("latency_ms"),
                "status": "ok",
            })
        except Exception as exc:
            rows.append({
                "case_id": case["case_id"],
                "issue_axis": case["issue_axis"],
                "issue_id": case["issue_id"],
                "formula_assessment": formula,
                "formula_alert_en": formula_en,
                "status": "error",
                "error": str(exc),
            })

    ok = [row for row in rows if row["status"] == "ok"]
    result_by_case = {row["case_id"]: row for row in ok}
    gate = evaluate_gate(CASES)
    # 이번 실행에 성공 행이 없으면 직전 검증 이력(HEAD 유지 파일)으로 T1를 분류한다.
    queue_source = result_by_case or _load_latest_results()
    queue_info = export_qa_queue(CASES, queue_source)

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": "tev1",
        "endpoint": ENDPOINT,
        "purpose": "advisory comparison & discrepancy audit against deterministic Risk Signal Score; not the official alert source",
        "case_count": len(rows),
        "successful_calls": len(ok),
        "agreement_with_formula_count": len(ok) - discrepancy_count,
        "discrepancy_with_formula_count": discrepancy_count,
        "discrepancy_case_ids": [
            row["case_id"] for row in ok if row.get("formula_vs_tev1_discrepancy")
        ],
        "gate": gate,
        "performance_claim_allowed": gate["performance_claim_allowed"],
        "qa_queue": queue_info,
        "results": rows,
    }
    # 기록 보존: 호출이 한 건도 성공하지 못했고 기존 latest에 성공 행이 있으면
    # 검증 이력을 덮어쓰지 않고 별도 error-run 파일로 남긴다.
    previous_ok = _load_latest_results()
    if len(ok) == 0 and previous_ok:
        output["note"] = "tev1 호출 0건 성공 — 기존 latest 검증 이력을 보존하고 error-run으로 별도 저장함"
        write_target = ERROR_RUN_OUTPUT
    else:
        write_target = OUTPUT
    write_target.parent.mkdir(parents=True, exist_ok=True)
    write_target.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    output["_written_to"] = str(write_target)
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="tev1 동결 백테스트 + 합격 게이트 + QA 검수 큐")
    parser.add_argument("--check-gate", action="store_true", help="오프라인 게이트 점검만 수행")
    parser.add_argument("--export-qa-queue", action="store_true", help="오프라인 QA Stage 1 시트 발행만 수행")
    args = parser.parse_args(argv)

    if args.check_gate:
        gate = evaluate_gate(CASES)
        print(json.dumps({"gate": gate}, ensure_ascii=False, indent=2))
        return 0 if gate["performance_claim_allowed"] else 1

    if args.export_qa_queue:
        info = export_qa_queue(CASES, _load_latest_results())
        print(json.dumps({"qa_queue": info}, ensure_ascii=False, indent=2))
        return 0

    output = run_audit()
    print(json.dumps({
        "output": output.get("_written_to", str(OUTPUT)),
        "case_count": output["case_count"],
        "successful_calls": output["successful_calls"],
        "agreement_count": output["agreement_with_formula_count"],
        "discrepancy_count": output["discrepancy_with_formula_count"],
        "discrepancy_case_ids": output["discrepancy_case_ids"],
        "gate_passed_count": f"{output['gate']['passed_count']}/{output['gate']['case_count']}",
        "performance_claim_allowed": output["performance_claim_allowed"],
        "qa_queue": output["qa_queue"],
        "comparison": {
            row["case_id"]: {
                "formula": f"{row['formula_assessment']['alert_level']} ({row['formula_alert_en']})",
                "tev1": row.get("tev1_choice"),
                "discrepancy": row.get("formula_vs_tev1_discrepancy"),
            }
            for row in output["results"] if row["status"] == "ok"
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
