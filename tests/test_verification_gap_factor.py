"""early-warning-v2 검증 상태 괴리 계수 단위 테스트 (DB·Ollama 불필요)
=====================================================================

VAL-20261123-02/03 후속(`7a0d64c`, 안 B 사용자 승인 2026-12-02)의
`calculate_alert_assessment` 계수 동작을 고정(characterize)한다.

- 계수값(1.0/0.75/0.5)은 QA recheck(2026-12-07)에서 조정될 수 있는 잠정값이다.
  조정 시 이 테스트의 기대값을 함께 갱신하고 SCORING_VERSION을 재상향해야 한다.
- 이 테스트는 현재 동작의 기록이지 성능 주장이 아니다(게이트 G4 미충족 유지).

    python tests/test_verification_gap_factor.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts" / "analysis"))

from analyze_signal_gap import (  # noqa: E402
    SCORING_VERSION,
    VERIFICATION_GAP_FACTORS,
    _provisional_verification_state,
    calculate_alert_assessment,
)

FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"  {'PASS' if condition else 'FAIL'}  {label}{f' — {detail}' if detail and not condition else ''}")
    if not condition:
        FAILURES.append(label)


def assess(verification_state=None, **overrides) -> dict:
    """경계 이동 검증용 기준 입력(공식3·독립3·근거6·합의80).

    수기 검증: gap=100×(0.5+0.5×1.0)=100, volume=6/15×100=40,
    coverage=2/3×60+6/6×40=80, agreement=80 →
    risk(None)=40+10+16+12=78.0(고경보), PARTIAL=30+10+16+12=68.0(경보),
    UNVERIFIED=20+10+16+12=58.0(경보).
    """
    params = dict(
        discrepancy_score=100,
        official_count=3,
        independent_count=3,
        public_count=0,
        consensus_agreement=80,
        evidence_count=6,
        verification_state=verification_state,
    )
    params.update(overrides)
    return calculate_alert_assessment(**params)


print("=" * 60)
print("[1] 계수 매핑 — VERIFICATION_GAP_FACTORS")
for state, expected in [("CROSS_VERIFIED", 1.0), ("PARTIALLY_CONFIRMED", 0.75), ("UNVERIFIED", 0.5)]:
    a = assess(state)
    check(f"{state} → 계수 {expected}", a["gap_verification_factor"] == expected,
          f"실측 {a['gap_verification_factor']}")
check("계수표 값 고정(잠정값 변경 감지)", VERIFICATION_GAP_FACTORS == {
    "CROSS_VERIFIED": 1.0, "PARTIALLY_CONFIRMED": 0.75, "UNVERIFIED": 0.5})

print("[2] 하위 호환 — 미지정(None)은 계수 1.0")
a_none = assess(None)
check("None → 계수 1.0", a_none["gap_verification_factor"] == 1.0)
check("None과 CROSS_VERIFIED 점수·판정 동일(verification_state 에코 필드 제외)",
      {k: v for k, v in a_none.items() if k != "verification_state"}
      == {k: v for k, v in assess("CROSS_VERIFIED").items() if k != "verification_state"})
check("None 시 gap=clamp(discrepancy)×(0.5+0.5×comparability)",
      a_none["signal_gap_score"] == 100.0, f"실측 {a_none['signal_gap_score']}")

print("[3] 알 수 없는 상태값 → UNVERIFIED(0.5) 폴백 (대소문자 구분 특성 고정)")
for odd in ["MAYBE", "cross_verified", "Partially_Confirmed", ""]:
    a = assess(odd)
    check(f"{odd!r} → 0.5 폴백", a["gap_verification_factor"] == 0.5,
          f"실측 {a['gap_verification_factor']}")

print("[4] 단조성 — 동일 입력에서 점수·괴리는 CROSS ≥ PARTIAL ≥ UNVERIFIED")
scores = [assess(s)["risk_signal_score"] for s in ("CROSS_VERIFIED", "PARTIALLY_CONFIRMED", "UNVERIFIED")]
gaps = [assess(s)["signal_gap_score"] for s in ("CROSS_VERIFIED", "PARTIALLY_CONFIRMED", "UNVERIFIED")]
check("risk_signal_score 단조 감소", scores[0] >= scores[1] >= scores[2], f"{scores}")
check("signal_gap_score 엄격 단조 감소", gaps[0] > gaps[1] > gaps[2], f"{gaps}")

print("[5] 경계 이동 — discrepancy 100·출처3+3·근거6·합의80")
check("None/CROSS: 78.0 → 고경보", assess("CROSS_VERIFIED")["risk_signal_score"] == 78.0
      and assess("CROSS_VERIFIED")["alert_level"] == "고경보")
check("PARTIALLY_CONFIRMED: 68.0 → 경보(한 단계 하향)",
      assess("PARTIALLY_CONFIRMED")["risk_signal_score"] == 68.0
      and assess("PARTIALLY_CONFIRMED")["alert_level"] == "경보")
check("UNVERIFIED: 58.0 → 경보", assess("UNVERIFIED")["risk_signal_score"] == 58.0
      and assess("UNVERIFIED")["alert_level"] == "경보")

print("[6] 잠정 검증 상태 판정 규칙 (_provisional_verification_state)")
check("(공식1,독립1,근거2) → PARTIALLY_CONFIRMED",
      _provisional_verification_state(1, 1, 2) == "PARTIALLY_CONFIRMED")
for args, why in [((1, 1, 1), "근거 1건"), ((0, 2, 5), "공식 없음"), ((2, 0, 5), "독립 없음"), ((0, 0, 0), "전무")]:
    check(f"{args} → UNVERIFIED ({why})", _provisional_verification_state(*args) == "UNVERIFIED")
check("잠정 판정은 CROSS_VERIFIED를 만들지 않음",
      all(_provisional_verification_state(o, i, e) != "CROSS_VERIFIED"
          for o in range(4) for i in range(4) for e in range(4)))

print("[7] 출력 계약·가드레일 우선")
a = assess("PARTIALLY_CONFIRMED")
for key in ("scoring_version", "risk_signal_score", "signal_gap_score", "verification_state",
            "gap_verification_factor", "alert_level", "human_review_required"):
    check(f"출력 키 존재: {key}", key in a)
check("scoring_version = early-warning-v2", a["scoring_version"] == SCORING_VERSION == "early-warning-v2")
check("verification_state 원값 보존", a["verification_state"] == "PARTIALLY_CONFIRMED")
weak = assess("CROSS_VERIFIED", official_count=1, independent_count=0, evidence_count=1)
check("근거 부족 시 계수와 무관하게 '확인 필요' 우선",
      weak["alert_level"] == "확인 필요" and weak["human_review_required"] is True)

print("[8] 입력 클램프")
check("discrepancy 150 → 100 클램프", assess("CROSS_VERIFIED", discrepancy_score=150)["signal_gap_score"] == 100.0)
check("discrepancy 비수치 → 0 처리", assess("CROSS_VERIFIED", discrepancy_score="abc")["signal_gap_score"] == 0.0)

print("=" * 60)
if FAILURES:
    print(f"FAIL {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("ALL PASS — early-warning-v2 계수 동작 고정 (성능 주장 아님)")
