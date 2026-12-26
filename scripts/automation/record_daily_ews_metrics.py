"""
record_daily_ews_metrics.py
===========================
노트북이 꺼져 있어도 GitHub Actions(또는 로컬 배치)에서 매일 1회 실행해
조기경보(EWS) 분모 지표를 append-only CSV에 누적하고, 선택적으로 Discord
Webhook 알림을 보낸다.

설계 근거:
  - docs/advisor_meeting/PRECISION_BASE_RATE_ALERT_RATE_DESIGN_20261217.md
  - VALIDATION_PLAN.md (§7 Abstention rate, §8 표현 원칙)

핵심 가드레일:
  1. 분모가 0이면 절대 0%/100%로 바꾸지 않고 "측정 대기 (N=0)"로 표기한다.
  2. `확인 필요`(INSUFFICIENT_EVIDENCE)는 점등(Alert)이 아니라 보류(Abstention)로 분리 집계한다.
  3. 사람 검수(Stage 1) 미잠금 경보는 `pending`으로 분리 계상하며 공식 Alert Rate/Precision으로 주장하지 않는다.
  4. Discord 알림은 `DISCORD_WEBHOOK_URL` 환경변수가 있을 때만 전송한다(미설정 시 정상 스킵).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[2]
SUMMARY_STD_PATH = ROOT / "data" / "automation" / "preprocess_summary_latest.json"
SUMMARY_HIGH_PATH = ROOT / "data" / "automation" / "preprocess_summary_high_purity_latest.json"
SIGNAL_GAP_PATH = ROOT / "data" / "signal_gap" / "signal_gap_analysis.json"
STAGE1_CSV_PATH = ROOT / "data" / "validation" / "pending_blind_review_stage1.csv"
DEFAULT_OUT_CSV = ROOT / "data" / "validation" / "daily_ews_metrics_log.csv"

CSV_FIELDS = [
    "date_utc",
    "recorded_at_utc",
    "raw_total",
    "std_clusters",
    "std_tier1",
    "std_tier2",
    "std_rejected",
    "high_clusters",
    "high_tier1",
    "sg_regions_total",
    "sg_watch_plus_pending",
    "sg_warning_plus_pending",
    "sg_abstention_count",
    "sg_pending_alert_ratio",
    "sg_abstention_ratio",
    "stage1_locked_count",
    "stage1_total_count",
    "precision_display",
    "alert_fatigue_flag",
    "notes",
]

WATCH_PLUS_LEVELS = {"주의", "경보", "고경보", "WATCH", "WARNING", "CRITICAL"}
WARNING_PLUS_LEVELS = {"경보", "고경보", "WARNING", "CRITICAL"}
ABSTENTION_LEVELS = {"확인 필요", "INSUFFICIENT_EVIDENCE", "", None}


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _count_stage1_locked(path: Path) -> tuple[int, int]:
    """Return (locked_count, total_count) from Stage 1 blind review CSV."""
    if not path.exists():
        return 0, 0
    locked = 0
    total = 0
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            locked_flag = str(row.get("stage1_locked") or "").strip().lower()
            decision = str(row.get("human_stage_decision") or row.get("stage_decision") or "").strip()
            if locked_flag in {"1", "true", "yes", "locked"} or bool(decision):
                locked += 1
    return locked, total


def build_metrics_row(now_utc: datetime | None = None) -> dict[str, Any]:
    now = now_utc or datetime.now(timezone.utc)
    date_utc = now.strftime("%Y-%m-%d")

    std = _load_json(SUMMARY_STD_PATH)
    high = _load_json(SUMMARY_HIGH_PATH)
    sg = _load_json(SIGNAL_GAP_PATH)

    std_in = std.get("input_counts") or {}
    std_out = std.get("output_counts") or {}
    high_out = high.get("output_counts") or {}

    sg_total = len(sg)
    watch_plus = 0
    warning_plus = 0
    abstention = 0
    for body in sg.values():
        lvl = (body or {}).get("alert_level")
        if lvl in ABSTENTION_LEVELS:
            abstention += 1
        if lvl in WATCH_PLUS_LEVELS:
            watch_plus += 1
        if lvl in WARNING_PLUS_LEVELS:
            warning_plus += 1

    pending_alert_ratio = round(watch_plus / sg_total, 4) if sg_total > 0 else "N/A"
    abstention_ratio = round(abstention / sg_total, 4) if sg_total > 0 else "N/A"

    stage1_locked, stage1_total = _count_stage1_locked(STAGE1_CSV_PATH)
    precision_display = "측정 대기 (N=0)" if stage1_locked == 0 else f"검수 잠금 N={stage1_locked} (산식 집계는 v_alert_validation_summary 기준)"

    # BofA 45% 상시 점등 방지 가드레일 (설계안 §2: 월 50% 초과 시 경고 플래그)
    alert_fatigue_flag = (
        "WARNING_HIGH_PENDING_RATIO"
        if isinstance(pending_alert_ratio, float) and pending_alert_ratio > 0.50
        else "OK"
    )

    notes = "pending_only_not_official_kpi" if stage1_locked == 0 else "has_locked_stage1_rows"
    if not std:
        notes += ";std_summary_missing"
    if not sg:
        notes += ";signal_gap_missing"

    return {
        "date_utc": date_utc,
        "recorded_at_utc": now.isoformat(),
        "raw_total": std_in.get("total_raw", ""),
        "std_clusters": std_out.get("canonical_clusters", ""),
        "std_tier1": std_out.get("tier_1_corroborated", ""),
        "std_tier2": std_out.get("tier_2_verified_entity", ""),
        "std_rejected": std_out.get("rejected_noise", ""),
        "high_clusters": high_out.get("canonical_clusters", ""),
        "high_tier1": high_out.get("tier_1_corroborated", ""),
        "sg_regions_total": sg_total,
        "sg_watch_plus_pending": watch_plus,
        "sg_warning_plus_pending": warning_plus,
        "sg_abstention_count": abstention,
        "sg_pending_alert_ratio": pending_alert_ratio,
        "sg_abstention_ratio": abstention_ratio,
        "stage1_locked_count": stage1_locked,
        "stage1_total_count": stage1_total,
        "precision_display": precision_display,
        "alert_fatigue_flag": alert_fatigue_flag,
        "notes": notes,
    }


def append_row(row: dict[str, Any], out_csv: Path, force: bool = False) -> bool:
    """Append row to CSV if date_utc not already logged (unless force=True). Returns True if written."""
    existing_dates: set[str] = set()
    file_exists = out_csv.exists()
    if file_exists:
        with out_csv.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for r in reader:
                d = str(r.get("date_utc") or "").strip()
                if d:
                    existing_dates.add(d)

    if not force and row["date_utc"] in existing_dates:
        print(f"[SKIP] {row['date_utc']} already recorded in {out_csv.relative_to(ROOT)} (use --force to append again).")
        return False

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("a", encoding="utf-8-sig" if not file_exists else "utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)
    print(f"[OK] Appended daily EWS metrics for {row['date_utc']} -> {out_csv}")
    return True


def format_discord_message(row: dict[str, Any]) -> str:
    ratio = row["sg_pending_alert_ratio"]
    ratio_str = f"{ratio * 100:.1f}%" if isinstance(ratio, float) else str(ratio)
    abs_ratio = row["sg_abstention_ratio"]
    abs_str = f"{abs_ratio * 100:.1f}%" if isinstance(abs_ratio, float) else str(abs_ratio)
    return (
        f"**[EWS 일일 지표 스냅샷 · {row['date_utc']} UTC]** *(노트북 미가동 클라우드 배치)*\n"
        f"• 입력 원문: `{row['raw_total']}`건 | Standard 클러스터: `{row['std_clusters']}` (T1 `{row['std_tier1']}` / T2 `{row['std_tier2']}` / 배제 `{row['std_rejected']}`)\n"
        f"• High-Purity: `{row['high_clusters']}` 클러스터 (T1 `{row['high_tier1']}`)\n"
        f"• Signal-Gap 권역(`N={row['sg_regions_total']}`): `WATCH+ pending` `{row['sg_watch_plus_pending']}`건 (`{ratio_str}`), `WARNING+ pending` `{row['sg_warning_plus_pending']}`건, 보류(`확인 필요`) `{row['sg_abstention_count']}`건 (`{abs_str}`)\n"
        f"• Stage 1 사람 검수: `{row['stage1_locked_count']} / {row['stage1_total_count']}` | Precision: **{row['precision_display']}**\n"
        f"• 경보 피로도 상태: `{row['alert_fatigue_flag']}`\n"
        f"*(※ 사람 검수 잠금 전 pending 수치는 공식 Alert Rate / Precision 성과가 아닙니다.)*"
    )


def send_discord_webhook(message: str, webhook_url: str) -> None:
    payload = json.dumps({"content": message}).encode("utf-8")
    req = Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "international-analysis-ews/1.0"},
        method="POST",
    )
    with urlopen(req, timeout=15) as resp:
        print(f"[OK] Discord webhook sent (HTTP {resp.status}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Record daily EWS denominator metrics (append-only CSV).")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_CSV, help="Output append-only CSV path.")
    parser.add_argument("--dry-run", action="store_true", help="Print metrics row and Discord message without writing/sending.")
    parser.add_argument("--force", action="store_true", help="Append even if date_utc already exists.")
    parser.add_argument("--notify", action="store_true", help="Send Discord notification if DISCORD_WEBHOOK_URL is set.")
    args = parser.parse_args()

    row = build_metrics_row()
    msg = format_discord_message(row)

    if args.dry_run:
        print("=== DRY RUN ===")
        print(json.dumps(row, ensure_ascii=False, indent=2))
        print("\n--- Discord preview ---")
        print(msg)
        return

    append_row(row, args.out, force=args.force)

    if args.notify:
        webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
        if not webhook:
            print("[SKIP] DISCORD_WEBHOOK_URL not set; skipping Discord notification.")
        else:
            send_discord_webhook(msg, webhook)


if __name__ == "__main__":
    main()
