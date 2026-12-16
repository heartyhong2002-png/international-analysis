"""
bridge_preprocess_lanes.py
==========================
4대 수집 레인(FAST, CONTEXT, OPINION, BASELINE)에서 수집된 원시 비정형 데이터를
읽어 4단계 지능형 다국어 전처리 + 1단계 멀티모달(이미지·영상·문서 메타데이터 & Alt-Text)
전처리(preprocess_signals.py)를 수행하고, 다운스트림(교차검증, LLM 분석, DB 적재)이
즉시 소비할 수 있는 표준 정형 스키마(Canonical Structured Schema)와 배제 감사 영수증
(Rejects Receipt)으로 변환·저장합니다.

안전 원칙:
- 수집기(scripts/collection/*) 및 원시 데이터(data/*) 수정 금지 (Read-Only 소비)
- Alert Level 임의 확정 금지 (모든 단일/군집 신호는 verification_state="UNVERIFIED" 유지)
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = DATA_DIR / "automation"
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "automation"))

from preprocess_signals import (  # noqa: E402
    CHOKEPOINT_MAPPINGS,
    SUPPLY_CHAIN_ITEMS,
    run_pipeline_preprocessing,
)

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def load_fast_lane() -> List[Dict[str, Any]]:
    """FAST 레인: 백악관 공식 RSS, 연방관보(Federal Register), 주요국 외교부 발표문,
    Congress.gov 의회 문서, GovInfo(GAO 보고서·청문 PDF), SEC EDGAR 기업 공시 로드."""
    records: List[Dict[str, Any]] = []

    # 1. White House Official
    wh_path = DATA_DIR / "whitehouse_official" / "whitehouse_latest.json"
    if wh_path.exists():
        try:
            wh_data = json.loads(wh_path.read_text(encoding="utf-8"))
            for item in wh_data.get("records", []):
                records.append({
                    "title": item.get("title", ""),
                    "summary": item.get("summary", ""),
                    "url": item.get("source_url", ""),
                    "source": item.get("publisher") or item.get("source_id") or "The White House",
                    "source_type": item.get("source_type") or "official_statement",
                    "doc_type": item.get("document_type", ""),
                    "lane": "FAST",
                    "language": "en",
                    "published_at": item.get("published_at") or item.get("observed_at") or "",
                    "country_or_region": item.get("country", "US"),
                    "raw_ref": "data/whitehouse_official/whitehouse_latest.json",
                })
        except Exception as e:
            print(f"  [WARN] White House 로드 실패: {e}")

    # 2. Federal Register (공식 관보 PDF 원문 링크 pdf_url 및 doc_type 보존)
    fr_path = DATA_DIR / "federal_register" / "federal_register_latest.json"
    if fr_path.exists():
        try:
            fr_list = json.loads(fr_path.read_text(encoding="utf-8"))
            if isinstance(fr_list, list):
                for item in fr_list:
                    records.append({
                        "title": item.get("title", ""),
                        "summary": item.get("abstract", ""),
                        "url": item.get("html_url") or item.get("pdf_url") or "",
                        "pdf_url": item.get("pdf_url", ""),
                        "doc_type": f"Federal Register {item.get('doc_type') or 'Notice'} ({item.get('document_number') or ''})".strip(),
                        "source": item.get("agencies") or item.get("source_id") or "Federal Register",
                        "source_type": "regulation_notice",
                        "lane": "FAST",
                        "language": "en",
                        "published_at": item.get("publication_date") or item.get("observed_at") or "",
                        "country_or_region": "US",
                        "raw_ref": "data/federal_register/federal_register_latest.json",
                    })
        except Exception as e:
            print(f"  [WARN] Federal Register 로드 실패: {e}")

    # 3. Government Announcements (가장 최신 all_announcements_*.json 파일 선택)
    gov_dir = DATA_DIR / "gov_announcements"
    if gov_dir.exists():
        gov_files = sorted(gov_dir.glob("all_announcements_*.json"), reverse=True)
        if gov_files:
            latest_gov = gov_files[0]
            try:
                gov_list = json.loads(latest_gov.read_text(encoding="utf-8"))
                if isinstance(gov_list, list):
                    for item in gov_list:
                        records.append({
                            "title": item.get("title", ""),
                            "summary": item.get("description", ""),
                            "url": item.get("link", ""),
                            "source": item.get("source") or "Official Government",
                            "source_type": item.get("source_type") or "official_statement",
                            "lane": "FAST",
                            "language": "",
                            "published_at": item.get("pub_date", ""),
                            "country_or_region": ",".join(item.get("matched_issues") or []),
                            "raw_ref": f"data/gov_announcements/{latest_gov.name}",
                        })
            except Exception as e:
                print(f"  [WARN] Gov Announcements 로드 실패: {e}")

    # 4. Congress.gov (미국 의회 법안·청문 — 2026-12-05 신규 원천)
    cg_path = DATA_DIR / "congress_gov" / "congress_gov_latest.json"
    if cg_path.exists():
        try:
            cg_list = json.loads(cg_path.read_text(encoding="utf-8"))
            if isinstance(cg_list, list):
                for item in cg_list:
                    records.append({
                        "title": item.get("title", ""),
                        "summary": item.get("summary") or item.get("latest_action") or "",
                        "url": item.get("source_url") or item.get("api_url") or "",
                        "doc_type": f"Congress {item.get('doc_type') or 'bill'} ({item.get('chamber') or ''} {item.get('congress') or ''})".strip(),
                        "source": "US Congress (congress.gov)",
                        "source_type": "official_legislation",
                        "lane": "FAST",
                        "language": "en",
                        "published_at": item.get("publication_date") or item.get("observed_at") or "",
                        "country_or_region": "US",
                        "raw_ref": "data/congress_gov/congress_gov_latest.json",
                    })
        except Exception as e:
            print(f"  [WARN] Congress.gov 로드 실패: {e}")

    # 5. GovInfo (GAO 보고서·의회 청문 원문 PDF — 2024년 이후 발행본 우선)
    gi_path = DATA_DIR / "govinfo" / "govinfo_latest.json"
    if gi_path.exists():
        try:
            gi_list = json.loads(gi_path.read_text(encoding="utf-8"))
            if isinstance(gi_list, list):
                for item in gi_list:
                    pub_date = str(item.get("publication_date") or "")
                    if pub_date and pub_date < "2024-01-01":
                        continue
                    rec = {
                        "title": item.get("title", ""),
                        "summary": item.get("summary") or "",
                        "url": item.get("source_url") or item.get("pdf_url") or "",
                        "doc_type": f"GovInfo {item.get('collection_code') or ''} {item.get('doc_type') or ''} ({item.get('congress') or ''})".strip(),
                        "source": "GovInfo (govinfo.gov)",
                        "source_type": "official_document",
                        "lane": "FAST",
                        "language": "en",
                        "published_at": pub_date or item.get("observed_at") or "",
                        "country_or_region": "US",
                        "raw_ref": "data/govinfo/govinfo_latest.json",
                    }
                    if item.get("pdf_url"):
                        rec["pdf_url"] = item["pdf_url"]
                    records.append(rec)
        except Exception as e:
            print(f"  [WARN] GovInfo 로드 실패: {e}")

    # 6. SEC EDGAR (NVDA 등 핵심 공급망 기업 8-K 공시 — 시장·규제 신호, 2026-12-05 신규 원천)
    se_path = DATA_DIR / "sec_edgar" / "sec_edgar_latest.json"
    if se_path.exists():
        try:
            se_list = json.loads(se_path.read_text(encoding="utf-8"))
            if isinstance(se_list, list):
                for item in se_list:
                    company = item.get("company_name") or item.get("ticker") or "Filer"
                    records.append({
                        "title": item.get("title", ""),
                        "summary": item.get("summary") or f"{company} {item.get('form_type') or ''} filing (period {item.get('report_period') or 'n/a'})".strip(),
                        "url": item.get("source_url") or item.get("api_url") or "",
                        "doc_type": f"SEC {item.get('form_type') or 'filing'} ({item.get('accession_number') or ''})".strip(),
                        "source": f"SEC EDGAR {item.get('ticker') or ''} ({company})".strip(),
                        "source_type": item.get("doc_type") or "sec_filing",
                        "lane": "FAST",
                        "language": "en",
                        "published_at": item.get("publication_date") or item.get("observed_at") or "",
                        "country_or_region": "US",
                        "raw_ref": "data/sec_edgar/sec_edgar_latest.json",
                    })
        except Exception as e:
            print(f"  [WARN] SEC EDGAR 로드 실패: {e}")

    return records


def load_context_lane() -> List[Dict[str, Any]]:
    """CONTEXT 레인: 4대 권역 신호 괴리 RSS 및 텔레그램 공개 OSINT 로드."""
    records: List[Dict[str, Any]] = []
    sg_path = DATA_DIR / "signal_gap" / "rss_signal_gap_latest.csv"
    if sg_path.exists():
        try:
            with sg_path.open("r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    raw_stype = (row.get("Source_Type") or "").strip().lower()
                    stype = "state_media" if raw_stype == "official" else "independent_media"
                    records.append({
                        "title": row.get("Title", ""),
                        "summary": row.get("Summary", ""),
                        "url": row.get("Link", ""),
                        "source": row.get("Source_ID") or row.get("Feed_URL") or "SignalGap_RSS",
                        "source_type": stype,
                        "lane": "CONTEXT",
                        "language": "",
                        "published_at": row.get("Published_Date") or row.get("Observed_At_UTC") or "",
                        "country_or_region": row.get("Region", ""),
                        "raw_ref": "data/signal_gap/rss_signal_gap_latest.csv",
                    })
        except Exception as e:
            print(f"  [WARN] Signal Gap RSS 로드 실패: {e}")

    # 2. Telegram Public OSINT (신규 경량 JSON/CSV 포맷 연동)
    tg_json_path = DATA_DIR / "signal_gap" / "telegram_osint_latest.json"
    if tg_json_path.exists():
        try:
            tg_list = json.loads(tg_json_path.read_text(encoding="utf-8"))
            if isinstance(tg_list, list):
                for item in tg_list:
                    msg = (item.get("Message_Content") or "").strip()
                    title_part = msg[:160] + ("..." if len(msg) > 160 else "")
                    records.append({
                        "title": title_part,
                        "summary": msg,
                        "url": item.get("Source_URL", ""),
                        "image_url": item.get("Media_URL") or item.get("Photo_URL") or "",
                        "video_url": item.get("Video_URL") or "",
                        "source": f"Telegram_{item.get('Channel_ID', 'OSINT')}",
                        "source_type": "telegram_osint",
                        "lane": "CONTEXT",
                        "language": "",
                        "published_at": item.get("Observed_At_UTC") or item.get("Scraped_At") or "",
                        "country_or_region": item.get("Region", ""),
                        "raw_ref": "data/signal_gap/telegram_osint_latest.json",
                    })
        except Exception as e:
            print(f"  [WARN] Telegram OSINT JSON 로드 실패: {e}")

    return records


def load_opinion_lane() -> List[Dict[str, Any]]:
    """OPINION 레인: 로컬 포럼(PTT), Bluesky AT Protocol, X Public, GoogleNews 로컬 여론 로드."""
    records: List[Dict[str, Any]] = []
    op_path = DATA_DIR / "local_opinions" / "local_opinions_latest.csv"
    if op_path.exists():
        try:
            with op_path.open("r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    records.append({
                        "title": row.get("title_or_text", ""),
                        "summary": "",
                        "collector_theme": row.get("risk_theme", ""),
                        "url": row.get("url", ""),
                        "source": row.get("source_platform") or "Local_Opinion",
                        "source_type": "public_opinion_forum",
                        "lane": "OPINION",
                        "language": "",
                        "published_at": row.get("published_at") or row.get("collected_at") or "",
                        "country_or_region": row.get("country_or_region", ""),
                        "raw_ref": "data/local_opinions/local_opinions_latest.csv",
                    })
        except Exception as e:
            print(f"  [WARN] Local Opinions 로드 실패: {e}")

    # 2. Bluesky AT Protocol Public Search (외부 카드 링크·타이틀 및 미디어 필드 보존)
    bsky_path = DATA_DIR / "bluesky_public" / "bluesky_latest.json"
    if bsky_path.exists():
        try:
            bsky_list = json.loads(bsky_path.read_text(encoding="utf-8"))
            if isinstance(bsky_list, list):
                for item in bsky_list:
                    text = (item.get("text") or "").strip()
                    ext_title = (item.get("external_title") or "").strip()
                    title_str = ext_title if ext_title else (text[:160] + ("..." if len(text) > 160 else ""))
                    records.append({
                        "title": title_str,
                        "summary": text if ext_title else "",
                        "url": item.get("post_url") or item.get("external_link") or "",
                        "external_link": item.get("external_link", ""),
                        "external_title": ext_title,
                        "media_urls": item.get("media_urls", []),
                        "alt_texts": item.get("alt_texts", []),
                        "alt_text": item.get("alt_text", ""),
                        "source": f"Bluesky_{item.get('author_handle') or 'Public'}",
                        "source_type": "online_information_environment_signal",
                        "lane": "OPINION",
                        "language": item.get("language") if item.get("language") != "unknown" else "",
                        "published_at": item.get("published_at") or item.get("observed_at") or "",
                        "country_or_region": item.get("issue_tags") or "GLOBAL",
                        "raw_ref": "data/bluesky_public/bluesky_latest.json",
                    })
        except Exception as e:
            print(f"  [WARN] Bluesky Public JSON 로드 실패: {e}")

    # 3. X Public API
    x_path = DATA_DIR / "x_public" / "latest.json"
    if x_path.exists():
        try:
            x_data = json.loads(x_path.read_text(encoding="utf-8"))
            for item in x_data.get("records", []):
                records.append({
                    "title": item.get("text", ""),
                    "summary": "",
                    "url": item.get("url", ""),
                    "source": "X_Public_API",
                    "source_type": "online_information_environment_signal",
                    "lane": "OPINION",
                    "language": item.get("lang", ""),
                    "published_at": item.get("created_at", ""),
                    "country_or_region": "GLOBAL",
                    "raw_ref": "data/x_public/latest.json",
                })
        except Exception:
            pass

    return records


def load_baseline_sensor_summary() -> List[Dict[str, Any]]:
    """BASELINE / SENSOR 레인: 해협·운임·에너지 프록시 및 반도체 시장 지표 요약 로드."""
    sensors: List[Dict[str, Any]] = []
    
    # 1. 해협·운임·에너지 프록시
    m_path = DATA_DIR / "maritime_chokepoints" / "maritime_latest.csv"
    if m_path.exists():
        try:
            with m_path.open("r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    sensors.append({
                        "ticker": row.get("ticker", ""),
                        "asset_name": row.get("asset_name", ""),
                        "category": row.get("category", ""),
                        "latest_price": row.get("latest_price", ""),
                        "daily_change_pct": row.get("daily_change_pct", ""),
                        "risk_signal": row.get("risk_signal", ""),
                        "observed_at": row.get("observed_at", ""),
                    })
        except Exception:
            pass

    # 2. 반도체 장비·주요주·DRAM 현물 가격 센서
    semi_path = DATA_DIR / "semiconductor_market" / "semiconductor_latest.json"
    if semi_path.exists():
        try:
            with semi_path.open("r", encoding="utf-8", errors="replace") as f:
                semi_data = json.load(f)
                obs_time = semi_data.get("collected_at_utc", "")
                for eq in semi_data.get("equities_and_indices", []):
                    sensors.append({
                        "ticker": eq.get("ticker", ""),
                        "asset_name": eq.get("name", ""),
                        "category": f"Semiconductor_{eq.get('category', 'EQUITY')}",
                        "latest_price": str(eq.get("latest_price", "")),
                        "daily_change_pct": str(eq.get("day_change_pct", "")),
                        "risk_signal": eq.get("status_signal", ""),
                        "observed_at": obs_time,
                    })
                for sp in semi_data.get("spot_memory_prices", []):
                    sensors.append({
                        "ticker": sp.get("item", ""),
                        "asset_name": f"{sp.get('category', '')} {sp.get('item', '')}",
                        "category": "Memory_Spot_Price",
                        "latest_price": str(sp.get("avg_price", "")),
                        "daily_change_pct": str(sp.get("change_pct", "")),
                        "risk_signal": sp.get("status_signal", ""),
                        "observed_at": obs_time,
                    })
        except Exception:
            pass

    return sensors


def run_bridge(purity_mode: str = "standard") -> Dict[str, Any]:
    print("=" * 72)
    print(f"🌐 [4-Lane 전처리 브릿지] 모드={purity_mode.upper()} 원시 비정형 데이터 로드 및 정제 시작")
    print("=" * 72)

    fast_records = load_fast_lane()
    context_records = load_context_lane()
    opinion_records = load_opinion_lane()
    baseline_sensors = load_baseline_sensor_summary()

    all_raw = fast_records + context_records + opinion_records
    print(
        f"📥 [원시 레코드 집계] 총 {len(all_raw)}건 "
        f"(FAST={len(fast_records)}, CONTEXT={len(context_records)}, "
        f"OPINION={len(opinion_records)}, BASELINE_SENSORS={len(baseline_sensors)})"
    )

    clusters, rejects = run_pipeline_preprocessing(
        all_raw,
        purity_mode=purity_mode,
        return_rejects=True,
    )

    # 통계 집계
    reject_reason_counts = dict(Counter(r["reject_reason"] for r in rejects))
    reject_lane_counts = dict(Counter(r.get("lane", "UNSPECIFIED") for r in rejects))

    tier_counts = Counter(c.get("purity_tier", "UNSPECIFIED") for c in clusters)
    chokepoint_counts: Counter = Counter()
    supply_counts: Counter = Counter()
    event_counts: Counter = Counter()
    hotspot_counts: Counter = Counter()
    modality_counts: Counter = Counter()
    attachment_type_counts: Counter = Counter()
    language_counts: Counter = Counter()
    threat_severity_counts: Counter = Counter()
    actor_counts: Counter = Counter()
    cross_lingual_clusters = 0
    clusters_with_media = 0
    total_attachments = 0

    for c in clusters:
        for cp in c.get("chokepoints", []):
            chokepoint_counts[cp["code"]] += 1
        for sp in c.get("supply_chain_tags", []):
            supply_counts[sp] += 1
        for ev in c.get("event_types", []):
            event_counts[ev] += 1
        for hs in c.get("hotspot_regions", []):
            hotspot_counts[hs] += 1
        if c.get("has_visual_media"):
            clusters_with_media += 1
        for mod in c.get("visual_modalities", []):
            modality_counts[mod] += 1
        for att in c.get("media_attachments", []):
            total_attachments += 1
            attachment_type_counts[att.get("type", "unknown")] += 1
        
        # 언어 및 5W1H 이벤트 집계
        primary_lang = c.get("primary_language", "en")
        language_counts[primary_lang] += 1
        if c.get("is_cross_lingual"):
            cross_lingual_clusters += 1
        
        ev_tuple = c.get("event_tuple", {})
        if ev_tuple:
            t_sev = ev_tuple.get("threat_severity", "MONITORING")
            threat_severity_counts[t_sev] += 1
            w_code = ev_tuple.get("who_code", "UNKNOWN")
            actor_counts[w_code] += 1

    now_iso = datetime.now(timezone.utc).isoformat()

    canonical_payload = {
        "schema_version": "canonical_signals_v1.2_nlp_structured",
        "generated_at": now_iso,
        "purity_mode": purity_mode,
        "verification_policy": "Single-source and visual metadata signals remain UNVERIFIED; Alert Level is never determined in preprocessing.",
        "alert_level_set": False,
        "input_counts": {
            "total_raw": len(all_raw),
            "FAST": len(fast_records),
            "CONTEXT": len(context_records),
            "OPINION": len(opinion_records),
            "BASELINE_SENSORS": len(baseline_sensors),
        },
        "output_counts": {
            "canonical_clusters": len(clusters),
            "rejected_noise": len(rejects),
            "tier_1_corroborated": tier_counts.get("TIER_1_CORROBORATED", 0),
            "tier_2_verified_entity": tier_counts.get("TIER_2_VERIFIED_ENTITY", 0),
            "multi_source_clusters": sum(1 for c in clusters if c["unique_sources_count"] >= 2),
            "cross_lingual_clusters": cross_lingual_clusters,
            "clusters_with_visual_media": clusters_with_media,
            "total_media_attachments": total_attachments,
        },
        "baseline_market_sensors": baseline_sensors,
        "signals": clusters,
    }

    rejects_payload = {
        "schema_version": "preprocess_rejects_v1",
        "generated_at": now_iso,
        "purity_mode": purity_mode,
        "total_rejected": len(rejects),
        "reason_breakdown": reject_reason_counts,
        "lane_breakdown": reject_lane_counts,
        "rejects": rejects,
    }

    summary_payload = {
        "schema_version": "preprocess_summary_v1.2_nlp_structured",
        "generated_at": now_iso,
        "purity_mode": purity_mode,
        "alert_level_set": False,
        "verification_state_default": "UNVERIFIED",
        "input_counts": canonical_payload["input_counts"],
        "output_counts": canonical_payload["output_counts"],
        "tier_distribution": dict(tier_counts),
        "reject_reason_breakdown": reject_reason_counts,
        "chokepoint_distribution": {
            code: chokepoint_counts.get(code, 0) for code in CHOKEPOINT_MAPPINGS
        },
        "supply_chain_distribution": {
            item: supply_counts.get(item, 0) for item in SUPPLY_CHAIN_ITEMS
        },
        "event_type_distribution": dict(event_counts),
        "hotspot_distribution": dict(hotspot_counts),
        "language_distribution": dict(language_counts),
        "cross_lingual_cluster_count": cross_lingual_clusters,
        "threat_severity_distribution": dict(threat_severity_counts),
        "actor_distribution": dict(actor_counts),
        "visual_modality_distribution": dict(modality_counts),
        "media_attachment_type_distribution": dict(attachment_type_counts),
    }

    suffix = "_high_purity" if purity_mode == "high" else ""
    canonical_file = OUT_DIR / f"canonical_signals{suffix}_latest.json"
    rejects_file = OUT_DIR / f"preprocess_rejects{suffix}_latest.json"
    summary_file = OUT_DIR / f"preprocess_summary{suffix}_latest.json"

    canonical_file.write_text(json.dumps(canonical_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    rejects_file.write_text(json.dumps(rejects_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_file.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("-" * 72)
    print(f"✅ [산출물 저장 완료 (mode={purity_mode})]")
    print(f"  1) 정형 신호: {canonical_file.relative_to(ROOT)} ({len(clusters)}개 클러스터)")
    print(f"     - Tier-1 (다중출처 교차검증/공식): {tier_counts.get('TIER_1_CORROBORATED', 0)}건")
    print(f"     - Tier-2 (해협·공급망 직결 단일출처): {tier_counts.get('TIER_2_VERIFIED_ENTITY', 0)}건")
    print(f"     - 멀티모달 시각/문서 포함 클러스터: {clusters_with_media}건 (첨부 {total_attachments}개)")
    print(f"  2) 배제 영수증: {rejects_file.relative_to(ROOT)} ({len(rejects)}건 배제)")
    print(f"  3) 요약 통계: {summary_file.relative_to(ROOT)}")
    print(f"📊 [5대 해협 감지]: {dict(chokepoint_counts)}")
    print(f"📦 [한국 6대 공급망 감지]: {dict(supply_counts)}")
    print(f"🖼️ [시각 모달리티 감지]: {dict(modality_counts)} | 첨부유형: {dict(attachment_type_counts)}")
    print("=" * 72)

    return summary_payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="4대 수집 레인 원시 데이터 -> 표준 정형 신호 전처리 브릿지")
    parser.add_argument(
        "--purity-mode",
        choices=["standard", "high"],
        default="standard",
        help="전처리 순도 모드 (standard: 광범위 탐지, high: 하드 엔티티 및 다중출처 교차검증 엄선)",
    )
    args = parser.parse_args()
    run_bridge(purity_mode=args.purity_mode)
