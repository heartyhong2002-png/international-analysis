"""
fetch_sec_edgar.py — 미국 증권거래위원회(SEC EDGAR) 기업 분기/연간 실적 공시 수집기
=================================================================================

공식 API: https://data.sec.gov/submissions/CIK{cik10}.json (API Key 불필요, User-Agent 필수)
원칙:
- 0-Byte 무다운로드 원칙: 원문 HTML 바이너리를 다운로드하지 않고 메타데이터 + 공식 EDGAR URL + XBRL 수치 JSON만 저장
- 추적 대상: 글로벌 핵심 반도체·AI·장비 기업(NVDA, INTC, AMD, MU, AMAT, LRCX, KLAC, TSM, ASML)
- 수집 폼: 10-Q (분기보고서), 10-K (사업보고서), 8-K (실적발표/중대공시), 20-F/6-K (외국기업 공시)
- XBRL 수치 보존: data.sec.gov/api/xbrl/companyconcept/ 에서 매출·순이익을 공시 accession과 매칭하여
  summary 문장($115.84 billion 형식)과 financial_metrics 구조화 필드에 함께 저장
- accession_number 기반 중복 수집 방지 및 SEC Rate Limit 준수 (초당 10회 미만)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data" / "sec_edgar"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SOURCE_ID = "us_sec_edgar_api"
RELATIONSHIP_ROLE = "domestic_us"
PACKET = "A"
LICENSE_NOTE = "Public SEC EDGAR submissions & XBRL companyconcept APIs; no API key required; retain User-Agent and accession URL."

DEFAULT_USER_AGENT = "InternationalAnalysisBot/1.0 (OSINT SupplyChain Research; contact@example.com)"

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

XBRL_CONCEPTS = [
    ("us-gaap", "Revenues", "Revenues"),
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"),
    ("us-gaap", "NetIncomeLoss", "Net income"),
    ("ifrs-full", "Revenue", "Revenues"),
]


def _sec_headers() -> dict[str, str]:
    ua = (os.getenv("SEC_EDGAR_USER_AGENT") or "").strip() or DEFAULT_USER_AGENT
    return {"User-Agent": ua, "Accept": "application/json"}


def _format_currency(val: float, currency: str) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, f"{currency} ")
    abs_val = abs(val)
    if abs_val >= 1_000_000_000_000:
        return f"{sym}{val / 1_000_000_000_000:.2f} trillion"
    if abs_val >= 1_000_000_000:
        return f"{sym}{val / 1_000_000_000:.2f} billion"
    if abs_val >= 1_000_000:
        return f"{sym}{val / 1_000_000:.2f} million"
    return f"{sym}{val:,.0f}"


def _fetch_company_xbrl_metrics(
    session: requests.Session,
    cik10: str,
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """기업별 핵심 XBRL 개념(매출·순이익)을 수집해 accession_number 기준으로 묶는다."""
    by_accn: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    for taxonomy, tag, label in XBRL_CONCEPTS:
        url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik10}/{taxonomy}/{tag}.json"
        try:
            resp = session.get(url, headers=_sec_headers(), timeout=20)
            if resp.status_code == 404:
                continue
            if resp.status_code != 200:
                errors.append(f"{taxonomy}:{tag}: HTTP {resp.status_code}")
                continue
            payload = resp.json()
            units = payload.get("units") or {}
            unit_key = "USD" if "USD" in units else ("EUR" if "EUR" in units else next(iter(units), None))
            if not unit_key:
                continue
            for fact in units[unit_key]:
                accn = str(fact.get("accn") or "").strip()
                val = fact.get("val")
                if not accn or not isinstance(val, (int, float)) or fact.get("form") not in TARGET_FORMS:
                    continue
                metric = {
                    "label": label,
                    "value": val,
                    "formatted": _format_currency(val, unit_key),
                    "currency": unit_key,
                    "start": fact.get("start") or "",
                    "end": fact.get("end") or "",
                    "frame": fact.get("frame") or f"{fact.get('fy') or ''}{fact.get('fp') or ''}".strip(),
                    "form": fact.get("form") or "",
                    "accession_number": accn,
                }
                by_accn.setdefault(accn, []).append(metric)
        except Exception as exc:
            errors.append(f"{taxonomy}:{tag}: {type(exc).__name__}")
        time.sleep(0.15)

    for accn in by_accn:
        best_by_label: dict[str, tuple[tuple[str, int], dict[str, Any]]] = {}
        for m in by_accn[accn]:
            try:
                dur = (datetime.fromisoformat(m["end"]).date() - datetime.fromisoformat(m["start"]).date()).days
            except ValueError:
                dur = 0
            rank = (m["end"], -dur)
            prev = best_by_label.get(m["label"])
            if prev is None or rank > prev[0]:
                best_by_label[m["label"]] = (rank, m)
        by_accn[accn] = [v for _, v in sorted(best_by_label.values(), key=lambda x: x[1]["label"])]

    return by_accn, errors


def _latest_metrics_fallback(by_accn: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """8-K 등 XBRL 수치가 없는 공시에는 기업의 최신 분기/연간 수치를 평시 맥락으로 첨부한다."""
    latest_by_label: dict[str, dict[str, Any]] = {}
    for accn_metrics in by_accn.values():
        for m in accn_metrics:
            prev = latest_by_label.get(m["label"])
            if prev is None or (m["end"], m["accession_number"]) > (prev["end"], prev["accession_number"]):
                latest_by_label[m["label"]] = m
    return list(latest_by_label.values())


def fetch_sec_filings(per_company: int = 5, with_xbrl_metrics: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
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
                resp = session.get(url, headers=_sec_headers(), timeout=20)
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
                items_list = recent.get("items") or []
                is_xbrl_list = recent.get("isXBRL") or []

                xbrl_by_accn: dict[str, list[dict[str, Any]]] = {}
                xbrl_errors: list[str] = []
                if with_xbrl_metrics:
                    xbrl_by_accn, xbrl_errors = _fetch_company_xbrl_metrics(session, cik10)
                fallback_metrics = _latest_metrics_fallback(xbrl_by_accn) if xbrl_by_accn else []

                added = 0
                with_metrics = 0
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
                    f_items = items_list[idx] if idx < len(items_list) else ""
                    f_xbrl = bool(is_xbrl_list[idx]) if idx < len(is_xbrl_list) else False
                    acc_nodash = acc.replace("-", "")
                    source_url = (
                        f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{p_doc}"
                        if p_doc
                        else f"https://www.sec.gov/edgar/browse/?CIK={cik10}"
                    )

                    metrics = xbrl_by_accn.get(acc) or fallback_metrics
                    if metrics:
                        with_metrics += 1
                        metric_str = "; ".join(
                            f"{m['label']} {m['formatted']} ({m['start']}~{m['end']})" if m["start"] else f"{m['label']} {m['formatted']}"
                            for m in metrics
                        )
                        summary = (
                            f"{cname} ({ticker}) SEC {form} filing | Filing Date: {f_date} | Period: {r_date} | "
                            f"{p_desc or p_doc} | XBRL: {metric_str}"
                        )
                    else:
                        summary = f"{cname} ({ticker}) SEC {form} filing | Filing Date: {f_date} | Period: {r_date} | {p_desc or p_doc}".strip()
                    if f_items:
                        summary += f" | Items: {f_items}"

                    title = f"[{ticker}] {cname} — Form {form} ({f_date})"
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
                        "primary_doc_description": p_desc,
                        "filing_items": f_items,
                        "is_xbrl": f_xbrl,
                        "summary": summary,
                        "source_url": source_url,
                        "canonical_url": source_url,
                        "api_url": url,
                        "raw_ref": "data/sec_edgar/sec_edgar_latest.json",
                        "financial_metrics": metrics,
                        "issue_tags": "Semiconductor_Supply_Chain;Corporate_Earnings",
                        "content_hash": content_hash,
                        "observed_at": observed_at,
                        "license_access_note": LICENSE_NOTE,
                    })
                    added += 1
                    if added >= per_company:
                        break

                print(f"  ✓ [{ticker}] {cname}: {added}건 수집 완료 (XBRL 수치 포함: {with_metrics}건)")
                company_receipts.append({
                    "ticker": ticker,
                    "http_status": 200,
                    "status": "SUCCESS",
                    "items": added,
                    "items_with_xbrl_metrics": with_metrics,
                    "xbrl_errors": xbrl_errors,
                })
            except Exception as exc:
                print(f"  ❌ [{ticker}] 수집 오류: {exc}")
                company_receipts.append({"ticker": ticker, "http_status": None, "status": "FAILED", "items": 0})

            time.sleep(0.2)

    ok_cnt = sum(1 for c in company_receipts if c["status"] == "SUCCESS")
    status = "SUCCESS" if ok_cnt == len(WATCH_COMPANIES) else ("PARTIAL" if ok_cnt > 0 else "FAILED")
    return documents, {"status": status, "companies": company_receipts, "xbrl_metrics_enabled": with_xbrl_metrics}


def save_filings_and_receipt(documents: list[dict[str, Any]], meta: dict[str, Any], dry_run: bool = False) -> None:
    observed_at = datetime.now(timezone.utc).isoformat()
    json_path = DATA_DIR / "sec_edgar_latest.json"
    csv_path = DATA_DIR / "sec_edgar_latest.csv"
    receipt_path = DATA_DIR / "receipt_latest.json"

    with_metrics = sum(1 for d in documents if d.get("financial_metrics"))
    receipt = {
        "collector": "scripts/collection/fetch_sec_edgar.py",
        "source_id": SOURCE_ID,
        "relationship_role": RELATIONSHIP_ROLE,
        "packet": PACKET,
        "observed_at": observed_at,
        "total_items_collected": len(documents),
        "items_with_xbrl_metrics": with_metrics,
        "xbrl_metrics_enabled": meta.get("xbrl_metrics_enabled", True),
        "status": meta["status"],
        "companies": meta["companies"],
        "alert_level_set": False,
        "verification_state_set": False,
        "dry_run": dry_run,
        "notes": "0-byte SEC EDGAR filing metadata + XBRL companyconcept financial metrics (Revenues, Net income).",
    }

    if dry_run:
        print(f"\n[DRY-RUN | {meta['status']}] SEC EDGAR 수집 시험 완료: 총 {len(documents)}건, XBRL 수치 포함 {with_metrics}건 (운영 산출물 미기록)")
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(documents, f, ensure_ascii=False, indent=2)

    fieldnames = list(documents[0].keys()) if documents else [
        "source_id", "relationship_role", "packet", "ticker", "company_name",
        "cik", "form_type", "doc_type", "accession_number", "title",
        "publication_date", "report_period", "primary_doc_description", "filing_items",
        "is_xbrl", "summary", "source_url", "canonical_url", "api_url", "raw_ref",
        "financial_metrics", "issue_tags", "content_hash", "observed_at", "license_access_note",
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in documents:
            row_copy = dict(row)
            if isinstance(row_copy.get("financial_metrics"), list):
                row_copy["financial_metrics"] = json.dumps(row_copy["financial_metrics"], ensure_ascii=False)
            writer.writerow(row_copy)

    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)

    print(f"\n[{meta['status']}] SEC EDGAR 수집 완료: 총 {len(documents)}건 (XBRL 수치 포함: {with_metrics}건)")
    print(f"  - JSON: {json_path}")
    print(f"  - CSV:  {csv_path}")
    print(f"  - 영수증: {receipt_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="SEC EDGAR Corporate Filings Ingestion (10-Q/10-K/8-K/20-F)")
    parser.add_argument("--per-company", type=int, default=5, help="기업당 최대 수집 공시 수 (기본: 5)")
    parser.add_argument("--limit", type=int, default=None, help="기업당 최대 수집 공시 수 (--per-company 별칭)")
    parser.add_argument("--no-xbrl-metrics", action="store_true", help="XBRL 수치 API 호출 생략(메타데이터만 수집)")
    parser.add_argument("--dry-run", action="store_true", help="실제 API 호출 후 영수증만 출력하고 파일 저장 생략")
    args = parser.parse_args()

    per_company = args.limit if args.limit is not None else args.per_company
    docs, meta = fetch_sec_filings(per_company=per_company, with_xbrl_metrics=not args.no_xbrl_metrics)
    save_filings_and_receipt(docs, meta, dry_run=args.dry_run)
    return 0 if meta["status"] in {"SUCCESS", "PARTIAL"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
