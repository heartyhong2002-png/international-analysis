"""cross_verify_events → CROSS_VERIFIED 승격 배선 (2026-12-10, opt-in).

설계: docs/handoff/CROSS_VERIFIED_INTEGRATION_DESIGN_20261207.md (P1~P6).
사용: analyze_signal_gap.py --with-cross-verification (기본 off — 미지정 시 거동 불변).

원칙:
- 단방향 승격(P3): 잠정 PARTIALLY_CONFIRMED → CROSS_VERIFIED만 허용.
  사건 부재·GDELT 부분 수집은 강등 근거가 아니다(fail-closed → 잠정 유지).
- 신선도(P1·P6): 검증 산출물 generated_at과 사건 verified_at·event_date가
  모두 창(기본 72h) 이내여야 한다. 66일 된 산출물로 승격하는 오염을 차단.
- 물리/시장 채널(P2): 정보환경 채널 2개(여론+텔레그램)만으로는 승격하지 않는다.
- REFUTED(P4): 승격 금지 + 사람 검수 플래그(자동 강등도 금지).
- provenance(P5): 승격 판단 근거(사건 ID·채널·시각·사유)를 결과에 남긴다.

산식·계수·임계값은 변경하지 않는다. SCORING_VERSION v3 재상향은
§10.4.7에 따라 QA 통보 후 결정한다(통보문: CROSS_WIRING_QA_NOTIFICATION_20261210.md).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_MAX_AGE_HOURS = 72.0
PHYSICAL_MARKET_CHANNELS = frozenset({"maritime_chokepoint", "freight_market"})
VERSION_POLICY_NOTE = "scoring_version v2 유지 — v3 재상향은 QA 통보 후 결정(§10.4.7)"


def load_region_map(path: Path) -> dict | None:
    """권역↔컨텍스트 매핑(JSON). 부재·손상 시 None(fail-closed)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and "regions" in data else None
    except (OSError, json.JSONDecodeError):
        return None


def load_verification_payload(path: Path) -> dict | None:
    """cross_verify_events 산출물 로드. 부재·손상 시 None(fail-closed)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and "verified_events" in data else None
    except (OSError, json.JSONDecodeError):
        return None


def _parse_ts(value) -> datetime | None:
    """ISO 시각/날짜-only 문자열을 UTC aware datetime으로. 실패 시 None."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _event_matches_region(event: dict, cfg: dict) -> bool:
    """geo_country 단독 매핑은 불안전(Belgium 사례) — 국가 목록 + 텍스트 키워드 병용."""
    geo = (event.get("geo_country") or "").strip().lower()
    countries = {c.lower() for c in cfg.get("countries", [])}
    if geo and geo in countries:
        return True
    text = f"{event.get('event_title', '')} {event.get('event_summary', '')} {geo}".lower()
    return any(k.lower() in text for k in cfg.get("keywords", []))


def evaluate_promotion(
    region: str,
    payload: dict | None,
    region_map: dict | None,
    now: datetime | None = None,
) -> dict:
    """권역별 CROSS_VERIFIED 승격 판정(P1~P6). 승격 외에는 항상 잠정 유지."""
    now = now or datetime.now(timezone.utc)
    info = {
        "enabled": True,
        "promoted": False,
        "verification_state": None,
        "reason": "",
        "verification_source": "cross_verify_events",
        "verified_event_ids": [],
        "matched_channels": [],
        "verified_at": None,
        "refuted_flag": False,
        "scoring_version_policy": VERSION_POLICY_NOTE,
    }
    if payload is None or region_map is None:
        info["reason"] = "verification_input_missing"
        return info

    max_age = float(region_map.get("max_age_hours", DEFAULT_MAX_AGE_HOURS))
    cutoff = now - timedelta(hours=max_age)
    info["max_age_hours"] = max_age
    info["output_generated_at"] = payload.get("generated_at")

    gen = _parse_ts(payload.get("generated_at"))
    if gen is None or gen < cutoff:
        info["reason"] = "verification_output_stale"  # P6
        return info

    cfg = (region_map.get("regions") or {}).get(region)
    if not cfg:
        info["reason"] = "region_not_covered"
        return info

    mapped = [e for e in payload.get("verified_events", []) if _event_matches_region(e, cfg)]
    if not mapped:
        info["reason"] = "no_mapped_events"  # P3 — 부재는 강등 근거 아님
        return info

    if any(e.get("verification_state") == "REFUTED" for e in mapped):
        info["refuted_flag"] = True  # P4 — 사람 검수 사안, 자동 강등 금지
        info["reason"] = "refuted_event_present_human_review"
        info["verified_event_ids"] = [e.get("event_id") for e in mapped]
        return info

    physical = set(region_map.get("physical_market_channels", PHYSICAL_MARKET_CHANNELS))
    eligible = []
    for e in mapped:
        if e.get("verification_state") != "CROSS_VERIFIED":
            continue
        channels = set(e.get("matched_channels") or [])
        if int(e.get("distinct_channel_count") or 0) < 2 or not (channels & physical):
            continue  # P2
        v_at = _parse_ts(e.get("verified_at"))
        e_date = _parse_ts(e.get("event_date"))
        if v_at is None or e_date is None or v_at < cutoff or e_date < cutoff:
            continue  # P1
        eligible.append(e)

    if not eligible:
        info["reason"] = "no_eligible_corroboration"
        info["verified_event_ids"] = [e.get("event_id") for e in mapped]
        return info

    info["promoted"] = True
    info["verification_state"] = "CROSS_VERIFIED"
    info["reason"] = "promoted"
    info["verified_event_ids"] = [e.get("event_id") for e in eligible]
    info["matched_channels"] = sorted({c for e in eligible for c in (e.get("matched_channels") or [])})
    info["verified_at"] = max(e.get("verified_at") for e in eligible)
    return info
