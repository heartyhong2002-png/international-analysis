"""GeoPandas Spatial Risk Overlay Prototype (EPSG:4326 -> EPSG:6933 Buffer & Spatial Join).

Applies cadastral/GIS spatial concepts (CRS projection, metric buffering, polygon/point overlay)
to map geocoded OSINT signals against maritime chokepoints and semiconductor supply-chain hubs.

Note: Spatial exposure is an auxiliary analytical signal; it does NOT override deterministic
Alert Levels or human review gates.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import Point

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ASSETS_GEOJSON = PROJECT_ROOT / "config" / "spatial" / "supply_chain_assets.geojson"
CANONICAL_JSON = PROJECT_ROOT / "data" / "automation" / "canonical_signals_latest.json"
OUT_DIR = PROJECT_ROOT / "data" / "spatial"

# Deterministic Multilingual Gazetteer (lon, lat) in WGS84 (EPSG:4326)
PLACE_GAZETTEER: list[tuple[str, str, float, float]] = [
    (r"\bhormuz\b|호르무즈|霍尔木兹|霍爾木茲|ホルムズ|هرمز|Ормуз", "Strait of Hormuz", 56.35, 26.57),
    (r"\btaiwan\b|\btaipei\b|\btsmc\b|\bhsinchu\b|대만|台灣|台湾|台海|臺海|台北|臺北|台積電|台积电|台湾積体|Тайвань", "Taiwan / Hsinchu", 121.00, 24.78),
    (r"\bred sea\b|\bsuez\b|\bhouthi\b|\byemen\b|홍해|수에즈|红海|紅海|胡塞|苏伊士|蘇伊士|紅海|イエメン|フーシ|الحوثي|البحر الأحمر|باب المندب|السويس|хусит|Красн\w*\s+мор", "Red Sea / Bab el-Mandeb", 43.30, 12.60),
    (r"\bmalacca\b|\bsingapore\b|말라카|싱가포르|马六甲|馬六甲|新加坡|マラッカ|シンガポール|ملقا", "Strait of Malacca", 102.25, 2.20),
    (r"\bpanama\b|파나마|巴拿马|巴拿馬|パナマ|بنما|Панам", "Panama Canal", -79.75, 9.08),
    (r"\biran\b|\btehran\b|이란|테헤란|伊朗|德黑兰|德黑蘭|イラン|テヘラン|إيران|طهران|Иран", "Tehran, Iran", 51.39, 35.69),
    (r"\bisrael\b|\bgaza\b|\blebanon\b|\bsyria\b|이스라엘|가자|레바논|시리아|以色列|加沙|加薩|ガザ|イスラエル|غزة|إسرائيل|لبنان|Израиль|Газа", "Levant / Israel", 35.21, 31.77),
    (r"\bukraine\b|\bkyiv\b|\bblack sea\b|우크라이나|키이우|흑해|乌克兰|烏克蘭|ウクライナ|Украин|Киев", "Kyiv, Ukraine", 30.52, 50.45),
    (r"\brussia\b|\bmoscow\b|\bputin\b|\bbelarus\b|러시아|모스크바|벨라루스|俄罗斯|俄羅斯|莫斯科|ロシア|プーチン|Росси|Москв|Путин|Беларус", "Moscow, Russia", 37.62, 55.75),
    (r"\bkorea\b|\bseoul\b|\bpyongyang\b|\bsamsung\b|\bhynix\b|한국|북한|서울|평양|삼성|하이닉스|韩国|韓國|朝鲜|朝鮮|韓国|北朝鮮|サムスン|Коре", "Korean Peninsula", 127.00, 37.55),
    (r"\bjapan\b|\btokyo\b|\bkumamoto\b|일본|도쿄|구마모토|日本|东京|東京|熊本|Япони", "Japan", 139.69, 35.69),
    (r"\bchina\b|\bbeijing\b|\bshanghai\b|중국|베이징|상하이|中国|中國|北京|上海|中共|Китай|Кита\w*|Пекин", "Beijing, China", 116.40, 39.90),
    (r"\basml\b|\bnetherlands\b|\bveldhoven\b|네덜란드|阿斯麦|阿斯麥|荷兰|荷蘭|オランダ", "Veldhoven, Netherlands", 5.41, 51.41),
    (r"\beurope\b|\beu\b|\bbrussels\b|유럽|브뤼셀|欧洲|歐洲|欧盟|歐盟|欧州|Европ|\bЕС\b", "Brussels, EU", 4.35, 50.85),
    (r"\bmexico\b|\bvenezuela\b|\bbrazil\b|멕시코|베네수엘라|브라질|墨西哥|委内瑞拉|巴西|メキシコ", "Mexico City", -99.13, 19.43),
    (r"\barizona\b|\bphoenix\b|\bchips act\b|애리조나|피닉스|亚利桑那|亞利桑那|アリゾナ", "Phoenix / Arizona Fab Hub", -112.07, 33.45),
    (r"\bunited states\b|\bu\.s\.\b|\bus\b|\bwashington\b|\bnvidia\b|미국|워싱턴|엔비디아|美国|美國|华盛顿|華盛頓|英伟达|輝達|米国|ワシントン|\bСША\b|Вашингтон", "Washington, D.C.", -77.04, 38.91),
]

PHYSICAL_RISK_RE = re.compile(
    r"\btanker\b|\bmine\b|\bstrike\b|\bmissile\b|\bdrone\b|\battack\b|\bblockade\b|"
    r"\bdrought\b|\btransit\b|\bshipping\b|\bmaritime\b|\bvessel\b|\bnavy\b|\bairstrike\b|"
    r"\bpipeline\b|\bseiz|\bearthquake\b|\brebels?\b|\bhouthi\b|\bport\b|\bchokepoint\b|"
    r"미사일|드론|공격|봉쇄|기뢰|유조선|항로|선박|해협|운하|가뭄|운송|공습|파이프라인|"
    r"導彈|导弹|封鎖|封锁|襲擊|袭击|軍演|军演|軍事|军事|艦隊|舰队|油輪|油轮|航運|航运|"
    r"удар|атак|мин[аыу]|танкер|ракет|беспилотник|غارة|صاروخ|هجوم|مسير",
    flags=re.IGNORECASE,
)

POLICY_RISK_RE = re.compile(
    r"\bsanction|\btariff|\bexport\s+control|\bcurbs?\b|\bban\b|\bembargo|\bofac\b|\bbis\b|"
    r"\bchips\s+act\b|\bsemiconductor|\bchip\b|\bgpu\b|\bnvidia\b|\btsmc\b|\basml\b|"
    r"\brare\s+earth|\bmineral|\bcxmt\b|\bsmic\b|\bfab\b|\bfoundry|\blithography|\binvestigation\b|"
    r"제재|관세|수출통제|금수|반도체|희토류|파운드리|노광|칩스법|"
    r"制裁|關稅|关税|出口管制|禁令|半導體|半导体|稀土|芯片|晶片|晶圓|晶圆|光刻|"
    r"санкци|тариф|пошлин|эмбарго|полупроводник|чип",
    flags=re.IGNORECASE,
)


def classify_risk_channel(title: str) -> str:
    """헤드라인 기준 물리·해상 교란 vs 정책·제재·기술 리스크 채널을 보조 분류한다."""
    has_physical = bool(PHYSICAL_RISK_RE.search(title))
    has_policy = bool(POLICY_RISK_RE.search(title))
    if has_physical and not has_policy:
        return "physical_maritime"
    if has_policy:
        return "policy_sanctions_tech"
    return "general_geopolitical"

MACRO_REGION_CENTROIDS: dict[str, tuple[str, float, float]] = {
    "EAST_ASIA": ("East Asia Centroid", 121.5, 31.2),
    "MIDDLE_EAST": ("Middle East Centroid", 46.5, 27.5),
    "EASTERN_EUROPE": ("Eastern Europe Centroid", 32.0, 50.0),
    "WESTERN_EUROPE": ("Western Europe Centroid", 5.4, 51.4),
    "NORTH_AMERICA": ("North America Centroid", -105.0, 36.0),
    "LATIN_AMERICA": ("Latin America Centroid", -80.0, 9.5),
    "SOUTHEAST_ASIA": ("Southeast Asia Centroid", 103.8, 1.35),
}


PHYSICAL_GRANULAR_ROLES = {"fab_hub", "maritime_port", "energy_terminal"}
PRECISE_GEO_METHODS = ("where_granular", "title_gazetteer")


def extract_where_granular(sig: dict[str, Any]) -> list[tuple[str, str, str, float, float]]:
    """전처리 5W1H의 세부 거점 좌표(팹·항만·터미널·수도)를 코드 기준 중복 제거해 반환한다."""
    raw_locs = (
        sig.get("where_granular")
        or (sig.get("event_tuple") or {}).get("where_granular")
        or []
    )
    found: list[tuple[str, str, str, float, float]] = []
    seen_codes: set[str] = set()
    for loc in raw_locs:
        if not isinstance(loc, dict):
            continue
        code = str(loc.get("code") or "").strip()
        if not code or code in seen_codes:
            continue
        try:
            lat = float(loc.get("lat"))
            lon = float(loc.get("lon"))
        except (TypeError, ValueError):
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            continue
        seen_codes.add(code)
        found.append((code, str(loc.get("name") or code), str(loc.get("role") or ""), lon, lat))
    return found


def geocode_signal_points(sig: dict[str, Any]) -> list[tuple[str, float, float, str, str, str]]:
    """신호 1건을 (place_name, lon, lat, geo_method, location_role, matched_term) 목록으로 지오코딩한다.

    우선순위: 물리 공급망 거점(where_granular) > 제목 지명사전(title_gazetteer)
    > 정책 수도(where_granular) > 광역 중심점(macro_region_centroid, 버퍼 산정 제외).
    """
    granular = extract_where_granular(sig)
    physical = [g for g in granular if g[2] in PHYSICAL_GRANULAR_ROLES]
    if physical:
        return [(name, lon, lat, "where_granular", role, f"where_granular:{code}") for code, name, role, lon, lat in physical]

    title = str(sig.get("representative_title") or sig.get("canonical_title") or "")
    for pattern, place_name, lon, lat in PLACE_GAZETTEER:
        m = re.search(pattern, title, flags=re.IGNORECASE)
        if m:
            return [(place_name, lon, lat, "title_gazetteer", "headline_place", m.group(0))]

    capitals = [g for g in granular if g[2] == "policy_capital"]
    if capitals:
        return [(name, lon, lat, "where_granular", role, f"where_granular:{code}") for code, name, role, lon, lat in capitals]

    where_raw = str((sig.get("event_tuple") or {}).get("where") or "")
    for token in [w.strip() for w in where_raw.split(",") if w.strip()]:
        if token in MACRO_REGION_CENTROIDS:
            place_name, lon, lat = MACRO_REGION_CENTROIDS[token]
            return [(place_name, lon, lat, "macro_region_centroid", "coarse_centroid", token)]
    return []


def run_spatial_overlay(buffer_km: float = 300.0) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    assets_gdf = gpd.read_file(ASSETS_GEOJSON).to_crs("EPSG:4326")

    raw = json.loads(CANONICAL_JSON.read_text(encoding="utf-8"))
    signals = raw.get("signals", [])

    sig_records: list[dict[str, Any]] = []
    for s in signals:
        sig_id = s.get("signal_id") or s.get("cluster_id")
        title_str = str(s.get("representative_title") or s.get("canonical_title") or "")
        risk_channel = classify_risk_channel(title_str)
        for place_name, lon, lat, geo_method, location_role, matched_term in geocode_signal_points(s):
            sig_records.append({
                "signal_id": sig_id,
                "title": title_str[:160],
                "purity_tier": s.get("purity_tier", "UNVERIFIED"),
                "unique_sources": int(s.get("unique_sources_count") or 1),
                "place_name": place_name,
                "geo_method": geo_method,
                "location_role": location_role,
                "matched_term": matched_term,
                "risk_channel": risk_channel,
                "geometry": Point(lon, lat),
            })

    if not sig_records:
        raise RuntimeError("No geocodable signals found in canonical_signals_latest.json")

    signals_gdf = gpd.GeoDataFrame(sig_records, crs="EPSG:4326")

    # Project to EPSG:6933 (World Cylindrical Equal Area, meters) for distortion-free metric buffering
    assets_m = assets_gdf.to_crs("EPSG:6933")
    signals_m = signals_gdf.to_crs("EPSG:6933")

    # Exclude coarse macro_region_centroid points from asset buffer/distance scoring to avoid false overlap
    precise_mask = signals_m["geo_method"].isin(PRECISE_GEO_METHODS)
    precise_signals_m = signals_m[precise_mask] if precise_mask.any() else signals_m

    buffers_m = precise_signals_m.copy()
    buffers_m["geometry"] = precise_signals_m.geometry.buffer(buffer_km * 1000.0)

    joined = gpd.sjoin(assets_m, buffers_m, how="left", predicate="intersects")

    asset_summaries: list[dict[str, Any]] = []
    for idx, asset_row in assets_m.iterrows():
        asset_id = asset_row["asset_id"]
        sub = joined[joined["asset_id"] == asset_id].dropna(subset=["signal_id"])
        overlap_cnt = int(sub["signal_id"].nunique())
        tier1_cnt = int(sub.loc[sub["purity_tier"] == "TIER_1_CORROBORATED", "signal_id"].nunique()) if overlap_cnt else 0
        physical_cnt = int(sub.loc[sub["risk_channel"] == "physical_maritime", "signal_id"].nunique()) if overlap_cnt else 0
        policy_cnt = int(sub.loc[sub["risk_channel"] == "policy_sanctions_tech", "signal_id"].nunique()) if overlap_cnt else 0

        # Exact metric nearest distance (km) in EPSG:6933 using precise geocoded signals
        nearest_km = round(float(precise_signals_m.geometry.distance(asset_row.geometry).min()) / 1000.0, 1)

        if tier1_cnt >= 3 or overlap_cnt >= 10:
            exposure = "HIGH"
        elif overlap_cnt >= 3:
            exposure = "MODERATE"
        elif overlap_cnt >= 1:
            exposure = "LOW"
        else:
            exposure = "NONE"

        assets_gdf.loc[idx, "overlapping_signals"] = overlap_cnt
        assets_gdf.loc[idx, "tier1_overlapping"] = tier1_cnt
        assets_gdf.loc[idx, "physical_overlapping"] = physical_cnt
        assets_gdf.loc[idx, "policy_overlapping"] = policy_cnt
        assets_gdf.loc[idx, "nearest_signal_km"] = nearest_km
        assets_gdf.loc[idx, "spatial_exposure_level"] = exposure

        asset_summaries.append({
            "asset_id": asset_id,
            "name": asset_row["name"],
            "asset_type": asset_row["asset_type"],
            "sector": asset_row["sector"],
            "overlapping_signals": overlap_cnt,
            "tier1_overlapping": tier1_cnt,
            "physical_overlapping": physical_cnt,
            "policy_overlapping": policy_cnt,
            "nearest_signal_km": nearest_km,
            "spatial_exposure_level": exposure,
        })

    assets_out = OUT_DIR / "spatial_assets_exposure.geojson"
    signals_out = OUT_DIR / "spatial_signals_latest.geojson"
    summary_out = OUT_DIR / "spatial_exposure_summary.json"

    assets_gdf.to_file(assets_out, driver="GeoJSON")
    signals_gdf.to_file(signals_out, driver="GeoJSON")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "geopandas_version": gpd.__version__,
        "crs_input": "EPSG:4326",
        "crs_metric_analysis": "EPSG:6933",
        "buffer_km": buffer_km,
        "total_canonical_signals": len(signals),
        "geocoded_signals": int(signals_gdf["signal_id"].nunique()),
        "geocoded_points": int(len(signals_gdf)),
        "geocoded_signals_precise": int(signals_gdf.loc[signals_gdf["geo_method"].isin(PRECISE_GEO_METHODS), "signal_id"].nunique()),
        "geocoded_signals_where_granular": int(signals_gdf.loc[signals_gdf["geo_method"] == "where_granular", "signal_id"].nunique()),
        "geocoded_signals_title_gazetteer": int(signals_gdf.loc[signals_gdf["geo_method"] == "title_gazetteer", "signal_id"].nunique()),
        "geocoded_signals_centroid": int(signals_gdf.loc[signals_gdf["geo_method"] == "macro_region_centroid", "signal_id"].nunique()),
        "risk_channel_counts": {
            ch: int(signals_gdf.loc[signals_gdf["risk_channel"] == ch, "signal_id"].nunique())
            for ch in ("physical_maritime", "policy_sanctions_tech", "general_geopolitical")
        },
        "assets": sorted(asset_summaries, key=lambda x: (-x["overlapping_signals"], x["nearest_signal_km"])),
    }
    summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GeoPandas spatial risk overlay prototype.")
    parser.add_argument("--buffer-km", type=float, default=300.0, help="Metric buffer radius in km (EPSG:6933).")
    args = parser.parse_args()

    summary = run_spatial_overlay(buffer_km=args.buffer_km)
    print(f"=== GeoPandas {summary['geopandas_version']} Spatial Overlay (CRS: {summary['crs_metric_analysis']}, Buffer: {summary['buffer_km']}km) ===")
    print(f"Geocoded signals: {summary['geocoded_signals']} / {summary['total_canonical_signals']}")
    for a in summary["assets"]:
        print(
            f"- {a['asset_id']:20s} | {a['spatial_exposure_level']:8s} | "
            f"overlap={a['overlapping_signals']:3d} (T1={a['tier1_overlapping']:2d}) | "
            f"nearest={a['nearest_signal_km']:7.1f} km | {a['name']}"
        )


if __name__ == "__main__":
    main()
