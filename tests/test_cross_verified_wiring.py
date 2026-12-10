"""CROSS_VERIFIED 승격 배선 단위 테스트 (DB·Ollama 불필요, 2026-12-10).

설계안 P1~P6 규칙을 합성 입력으로 고정한다. 성능 주장 아님(게이트 G4 미충족 유지).
기존 tests/test_verification_gap_factor.py 기대값은 변경하지 않는다(기본 off 불변).

    python tests/test_cross_verified_wiring.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts" / "analysis"))

from cross_verification_wiring import evaluate_promotion, load_region_map  # noqa: E402

NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"  {'PASS' if condition else 'FAIL'}  {label}{f' — {detail}' if detail and not condition else ''}")
    if not condition:
        FAILURES.append(label)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def make_event(eid="EV1", country="Iran", state="CROSS_VERIFIED",
               channels=("maritime_chokepoint", "freight_market"),
               verified_age_h=1.0, event_age_h=2.0, title="Hormuz tanker incident",
               summary="naval escalation observed") -> dict:
    return {
        "event_id": eid,
        "geo_country": country,
        "event_title": title,
        "event_summary": summary,
        "verification_state": state,
        "matched_channels": list(channels),
        "distinct_channel_count": len(set(channels)),
        "verified_at": iso(NOW - timedelta(hours=verified_age_h)),
        "event_date": (NOW - timedelta(hours=event_age_h)).strftime("%Y-%m-%d"),
    }


def make_payload(events, gen_age_h=1.0) -> dict:
    return {
        "generated_at": iso(NOW - timedelta(hours=gen_age_h)),
        "verified_events": events,
    }


REGION_MAP = load_region_map(_ROOT / "config" / "verification_region_map.json")
check("설정 로드(실제 config 파일)", REGION_MAP is not None and "Middle_East" in REGION_MAP["regions"])

print("=" * 60)
print("[1] 승격 성공 — 신선 + 물리/시장 채널 2개 + 매핑")
info = evaluate_promotion("Middle_East", make_payload([make_event()]), REGION_MAP, now=NOW)
check("promoted=True", info["promoted"] is True, info["reason"])
check("state=CROSS_VERIFIED", info["verification_state"] == "CROSS_VERIFIED")
check("provenance: 사건 ID", info["verified_event_ids"] == ["EV1"])
check("provenance: 채널", set(info["matched_channels"]) == {"maritime_chokepoint", "freight_market"})
check("provenance: 사유·시각·버전정책", info["reason"] == "promoted" and info["verified_at"] and "QA" in info["scoring_version_policy"])

print("[2] P6 — 산출물 신선도 초과(66일 실측 사례 재현)")
info = evaluate_promotion("Middle_East", make_payload([make_event()], gen_age_h=66 * 24), REGION_MAP, now=NOW)
check("차단: verification_output_stale", not info["promoted"] and info["reason"] == "verification_output_stale")

print("[3] P1 — 사건 verified_at/event_date 신선도 초과")
info = evaluate_promotion("Middle_East", make_payload([make_event(verified_age_h=100)]), REGION_MAP, now=NOW)
check("verified_at 초과 차단", not info["promoted"] and info["reason"] == "no_eligible_corroboration")
info = evaluate_promotion("Middle_East", make_payload([make_event(event_age_h=100)]), REGION_MAP, now=NOW)
check("event_date 초과 차단", not info["promoted"] and info["reason"] == "no_eligible_corroboration")

print("[4] P2 — 정보환경 채널만으론 승격 금지")
info = evaluate_promotion("Middle_East", make_payload([make_event(channels=("local_public_opinion", "telegram_osint_public"))]), REGION_MAP, now=NOW)
check("정보채널 2개 차단", not info["promoted"] and info["reason"] == "no_eligible_corroboration")
info = evaluate_promotion("Middle_East", make_payload([make_event(channels=("maritime_chokepoint",))]), REGION_MAP, now=NOW)
check("단일 채널 차단", not info["promoted"])

print("[5] P3 — 단방향: 미커버 권역·사건 부재는 강등 없이 잠정 유지")
info = evaluate_promotion("Russia", make_payload([make_event()]), REGION_MAP, now=NOW)
check("Russia 미커버", not info["promoted"] and info["reason"] == "region_not_covered")
info = evaluate_promotion("Middle_East", make_payload([make_event(country="Peru", title="local election", summary="domestic politics")]), REGION_MAP, now=NOW)
check("매핑 사건 부재", not info["promoted"] and info["reason"] == "no_mapped_events")
check("어떤 경우에도 UNVERIFIED 강등 없음", info["verification_state"] is None)

print("[6] P4 — REFUTED는 승격 금지 + 사람 검수 플래그")
events = [make_event(), make_event(eid="EV2", state="REFUTED")]
info = evaluate_promotion("Middle_East", make_payload(events), REGION_MAP, now=NOW)
check("refuted_flag=True", info["refuted_flag"] is True)
check("승격 차단", not info["promoted"] and info["reason"] == "refuted_event_present_human_review")

print("[7] fail-closed — 입력 부재·손상")
info = evaluate_promotion("Middle_East", None, REGION_MAP, now=NOW)
check("payload None 차단", not info["promoted"] and info["reason"] == "verification_input_missing")
info = evaluate_promotion("Middle_East", make_payload([make_event()]), None, now=NOW)
check("region_map None 차단", not info["promoted"] and info["reason"] == "verification_input_missing")

print("[8] 키워드 매핑 — geo_country 단독 불안전(Belgium 사례)")
info = evaluate_promotion("Middle_East", make_payload([make_event(country="Belgium", title="Red Sea shipping reroute", summary="houthi attack on vessel")]), REGION_MAP, now=NOW)
check("키워드로 매핑·승격", info["promoted"] is True, info["reason"])

print("[9] China 권역 — 대만 컨텍스트 매핑")
info = evaluate_promotion("China", make_payload([make_event(country="Taiwan", title="Taiwan Strait drills", summary="blockade exercise", channels=("maritime_chokepoint", "local_public_opinion"))]), REGION_MAP, now=NOW)
check("대만 사건 승격", info["promoted"] is True, info["reason"])

print("=" * 60)
if FAILURES:
    print(f"FAIL {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("ALL PASS — 승격 배선 P1~P6 고정 (성능 주장 아님)")
