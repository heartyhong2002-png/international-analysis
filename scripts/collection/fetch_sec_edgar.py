"""
fetch_sec_edgar.py — 미국 증권거래위원회(SEC EDGAR) 기업 분기/연간 실적 공시 수집기
=================================================================================

공식 API: https://data.sec.gov/submissions/CIK{cik10}.json (API Key 불필요, User-Agent 필수)
원칙:
- 0-Byte 무다운로드 원칙: 원문 HTML/XBRL 바이너리를 다운로드하지 않고 메타데이터 + 공식 EDGAR URL만 저장
- 추적 대상: 글로벌 핵심 반도체·AI·장비 기업(NVDA, INTC, AMD, MU, AMAT, LRCX, KLAC, TSM, ASML)
- 수집 폼: 10-Q (분기보고서), 10-K (사업보고서), 8-K (실적발표/중대공시), 20-F/6-K (외국기업 공시)
- accession_number 기반 중복 수집 방지 및 SEC Rate Limit 준수 (초당 10회 미만)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "data" / "sec_edgar"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SOURCE_ID = "us_sec_edgar_api"
RELATIONSHIP_ROLE = "domestic_us"
PACKET = "B"
LICENSE_NOTE = "Public SEC EDGAR submissions API; no API key required; retain User-Agent and accession URL."

SEC_HEADERS = {
    "User-Agent": "InternationalAnalysisBot/1.0 (OSINT SupplyChain Research; contact@example.com)",
    "Accept": "application/json",
}

WATCH_COMPANIES = [
    {"ticker": "NVDA", "name": "NVIDIA Corp", "cik": "0001045810"},
    {"ticker": "INTC", "name": "Intel Corp", "cik": "0000050863"},
    {"ticker": "AMD", "name": "Advanced Micro Devices", "cik": "0000002488"},
    {"ticker": "MU", "name": "Micron Technology", "cik": "0000723125"},
    {"ticker": "AMAT", "name": "Applied Materials", "cik": "0000006951"},
    {"ticker": "LRCX", "name": "Lam Research", "cik": "0000707549"},
    {"ticker": "KLAC", "name": "KLA Corp", "cik": "0000319201"},
    {"ticker": "TSM", "name": "TSMC (ADR)", "cik": "0001046179"},
    {"ticker": "ASML", "name": "ASML Holding (ADR)", "cik": "0000937966"},
]

TARGET_FORMS = {"10-Q", "10-K", "8-K", "20-F", "6-K"}


def fetch_sec_filings(per_company: int = 5) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    observed_at = datetime.now(timezone.utc).isoformat()
    documents: list[dict[str, Any]] = []
    seen_acc: set[str] = set()
    company_receipts: list[dict[str, Any]] = []

    print(f"[{SOURCE_ID}] SEC EDGAR 기업 분기/연간 실적 공시 수집 중 ({len(WATCH_COMPANIES)}개 기업, 각 최대 {per_company}건)...")

    with requests.Session() as session:
        for comp in WATCH_COMPANIES:
            cik10 = comp["cik"].zfill(10)
            cik_num = str(int(cik10))
            ticker = comp["ticker"]
            cname = comp["name"]
            url = f"https://data.sec.gov/submissions/CIK{cik10}.json"

            try:
                resp = session.get(url, headers=SEC_HEADERS, timeout=20)
                if resp.status_code != 200:
                    print(f"  ⚠️ [{ticker}] HTTP {resp.status_code}")
                    company_receipts.append({"ticker": ticker, "http_status": resp.status_code, "status": "FAILED", "items": 0})
                    time.sleep(0.2)
                    continue

                data = resp.json()
                recent = (data.get("filings") or {}).get("recent") or {}
                forms = recent.get("form") or []
                dates = recent.get("filingDate") or []
                report_dates = recent.get("reportDate") or []
                acc_nums = recent.get("accessionNumber") or []
                primary_docs = recent.get("primaryDocument") or []
                descs = recent.get("primaryDocDescription") or []

                added = 0
                for idx, form in enumerate(forms):
                    if form not in TARGET_FORMS:
                        continue
                    acc = acc_nums[idx] if idx < len(acc_nums) else ""
                    if not acc or acc in seen_acc:
                        continue
                    seen_acc.add(acc)

                    f_date = dates[idx] if idx < len(dates) else ""
                    r_date = report_dates[idx] if idx < len(report_dates) else ""
                    p_doc = primary_docs[idx] if idx < len(primary_docs) else ""
                    p_desc = descs[idx] if idx < len(descs) else ""
                    acc_nodash = acc.replace("-", "")
                    source_url = (
                        f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{p_doc}"
                        if p_doc
                        else f"https://www.sec.gov/edgar/browse/?CIK={cik10}"
                    )

                    title = f"[{ticker}] {cname} — Form {form} ({f_date})"
                    summary = f"{cname} ({ticker}) SEC {form} filing | Filing Date: {f_date} | Period: {r_date} | {p_desc or p_doc}".strip()
                    content_hash = hashlib.sha256(f"{ticker}|{acc}|{form}".encode("utf-8", errors="ignore")).hexdigest()[:16]

                    documents.append({
                        "source_id": SOURCE_ID,
                        "relationship_role": RELATIONSHIP_ROLE,
                        "packet": PACKET,
                        "ticker": ticker,
                        "company_name": cname,
                        "cik": cik10,
                        "form_type": form,
                        "doc_type": f"sec_{form.lower().replace('-', '')}",
                        "accession_number": acc,
                        "title": title,
                        "publication_date": f_date,
                        "report_period": r_date,
                        "summary": summary,
                        "source_url": source_url,
                        "api_url": url,
                        "issue_tags": "Semiconductor_Supply_Chain;Corporate_Earnings",
                        "content_hash": content_hash,
                        "observed_at": observed_at,
                        "license_access_note": LICENSE_NOTE,
                    })
                    added += 1
                    if added >= per_company:
                        break

                print(f"  ✓ [{ticker}] {cname}: {added}건 수집 완료")
                company_receipts.append({"ticker": ticker, "http_status": 200, "status": "SUCCESS", "items": added})
            except Exception as exc:
                print(f"  ❌ [{ticker}] 수집 오류: {exc}")
                company_receipts.append({"ticker": ticker, "http_status": None, "status": "FAILED", "items": 0})

            time.sleep(0.2)  # SEC 10 req/s 제한 준수

    ok_cnt = sum(1 for c in company_receipts if c["status"] == "SUCCESS")
    status = "SUCCESS" if ok_cnt == len(WATCH_COMPANIES) else ("PARTIAL" if ok_cnt > 0 else "FAILED")
    return documents, {"status": status, "companies": company_receipts}


def save_filings_and_receipt(documents: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    observed_at = datetime.now(timezone.utc).isoformat()
    json_path = DATA_DIR / "sec_edgar_latest.json"
    csv_path = DATA_DIR / "sec_edgar_latest.csv"
    receipt_path = DATA_DIR / "receipt_latest.json"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(documents, f, ensure_ascii=False, indent=2)

    fieldnames = list(documents[0].keys()) if documents else [
        "source_id", "relationship_role", "packet", "ticker", "company_name",
        "cik", "form_type", "doc_type", "accession_number", "title",
        "publication_date", "report_period", "summary", "source_url", "api_url",
        "issue_tags", "content_hash", "observed_at", "license_access_note",
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        if documents:
            writer.writerows(documents)

    receipt = {
        "collector": "scripts/collection/fetch_sec_edgar.py",
        "source_id": SOURCE_ID,
        "relationship_role": RELATIONSHIP_ROLE,
        "packet": PACKET,
        "observed_at": observed_at,
        "total_items_collected": len(documents),
        "status": meta["status"],
        "companies": meta["companies"],
        "alert_level_set": False,
        "verification_state_set": False,
        "notes": "0-byte SEC EDGAR corporate earnings & filing metadata only.",
    }
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)

    print(f"\n[{meta['status']}] SEC EDGAR 수집 완료: 총 {len(documents)}건")
    print(f"  - JSON: {json_path}")
    print(f"  - CSV:  {csv_path}")
    print(f"  - 영수증: {receipt_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="SEC EDGAR Corporate Filings Ingestion (10-Q/10-K/8-K/20-F)")
    parser.add_argument("--per-company", type=int, default=5, help="기업당 최대 수집 공시 수 (기본: 5)")
    args = parser.parse_args()

    docs, meta = fetch_sec_filings(per_company=args.per_company)
    save_filings_and_receipt(docs, meta)
    return 0 if meta["status"] in {"SUCCESS", "PARTIAL"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
