"""Offline recheck of T9/T10 trigger logic against the stored 2026-12-10 audit.

Reads data/validation/multi_judge_audit_latest.json (no model calls), recomputes
needs_human_review per region with the updated evaluate_triggers() (NIM 2nd-stage
verdict -> T9, judge-vs-rule mismatch -> T10), verifies legacy T1-T8 triggers are
unchanged, verifies schema compatibility, and writes the recheck artifact to
data/validation/trigger_recheck_20261217.json.

Usage: .venv\\Scripts\\python.exe tests/recheck_triggers_20261217.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "validation"))

from run_multi_judge_audit import apply_escalation_triggers, evaluate_triggers  # noqa: E402

AUDIT_JSON = ROOT / "data" / "validation" / "multi_judge_audit_latest.json"
OUTPUT_JSON = ROOT / "data" / "validation" / "trigger_recheck_20261217.json"


def main() -> None:
    audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    rows = audit["results"]

    recheck_rows = []
    changed_nhr = []
    base_mismatches = []
    for row in rows:
        gov = row["governance"]
        nim = row.get("nim_escalation") or {}
        judge_rec = (row.get("presiding_judge") or {}).get("recommended_decision")

        # 1) Legacy logic (no NIM/judge) must reproduce the stored base triggers
        #    modulo T8 (random sample, applied after evaluate_triggers in the runner).
        base = evaluate_triggers(
            row["formula_alert_en"], row["tev1"], row["gemma2"], row["deepseek_r1"]
        )
        stored_base = [t for t in gov["triggers"] if t != "T8"]
        if base["triggers"] != stored_base:
            base_mismatches.append({
                "region": row["region"],
                "stored_base_triggers": stored_base,
                "recomputed_base_triggers": base["triggers"],
            })

        # 2) Recompute with T9/T10 on a copy (apply_escalation_triggers mutates).
        row_copy = json.loads(json.dumps(row))
        apply_escalation_triggers(row_copy)
        new_gov = row_copy["governance"]

        nhr_changed = new_gov["needs_human_review"] != gov["needs_human_review"]
        if nhr_changed:
            changed_nhr.append({
                "region": row["region"],
                "needs_human_review_before": gov["needs_human_review"],
                "needs_human_review_after": new_gov["needs_human_review"],
                "triggers_before": gov["triggers"],
                "triggers_after": new_gov["triggers"],
            })

        recheck_rows.append({
            "region": row["region"],
            "formula_alert_en": row["formula_alert_en"],
            "triggers_before": gov["triggers"],
            "triggers_after": new_gov["triggers"],
            "needs_human_review_before": gov["needs_human_review"],
            "needs_human_review_after": new_gov["needs_human_review"],
            "rule_recommended_decision": gov["rule_recommended_decision"],
            "nim_escalated_verdict": new_gov["nim_escalated_verdict"],
            "judge_recommended_decision": new_gov["judge_recommended_decision"],
            "t9_applied": "T9" in new_gov["triggers"] and "T9" not in gov["triggers"],
            "t10_applied": "T10" in new_gov["triggers"] and "T10" not in gov["triggers"],
        })

    # 3) Schema compatibility: every pre-existing key must still exist at the
    #    same nesting level (top-level, per-row, and per-row governance).
    def missing_keys(before: dict, after: dict) -> list[str]:
        return sorted(k for k in before if k not in after)

    schema_report = {"top_level_missing": missing_keys(audit, audit)}
    row_missing = {}
    gov_missing = {}
    for row in rows:
        row_copy = json.loads(json.dumps(row))
        apply_escalation_triggers(row_copy)
        m = missing_keys(row, row_copy)
        if m:
            row_missing[row["region"]] = m
        mg = missing_keys(row["governance"], row_copy["governance"])
        if mg:
            gov_missing[row["region"]] = mg
    schema_report["row_missing"] = row_missing
    schema_report["governance_missing"] = gov_missing
    schema_ok = not row_missing and not gov_missing

    new_nhr_count = sum(1 for r in recheck_rows if r["needs_human_review_after"])

    artifact = {
        "generated_at": audit.get("generated_at"),
        "source_file": str(AUDIT_JSON),
        "recheck_note": "Offline recheck of T9/T10 triggers; no model calls. "
                        "T9=NIM 2nd-stage verdict in {overstated, insufficient} (ignored when "
                        "Gemma worst is unsupported/unverifiable_source_missing). "
                        "T10=rule_recommended_decision vs judge recommendation mismatch.",
        "legacy_base_trigger_mismatches": base_mismatches,
        "needs_human_review_changed_regions": changed_nhr,
        "schema_compatibility": schema_report,
        "schema_ok": schema_ok,
        "needs_human_review_count_before": audit["needs_human_review_count"],
        "needs_human_review_count_after": new_nhr_count,
        "results": recheck_rows,
    }
    OUTPUT_JSON.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== Offline trigger recheck (T9/T10) ===")
    for r in recheck_rows:
        marker = " *CHANGED*" if r["needs_human_review_before"] != r["needs_human_review_after"] else ""
        print(
            f"- {r['region']:28s} | nhr {str(r['needs_human_review_before']):5s} -> "
            f"{str(r['needs_human_review_after']):5s}{marker} | "
            f"triggers {r['triggers_before']} -> {r['triggers_after']}"
        )
    print(f"\nLegacy base-trigger mismatches: {len(base_mismatches)}")
    print(f"needs_human_review changed regions: {[c['region'] for c in changed_nhr]}")
    print(f"Schema compatible (existing keys preserved): {schema_ok}")
    print(f"nhr count: {audit['needs_human_review_count']} -> {new_nhr_count}")
    print(f"Saved: {OUTPUT_JSON}")

    failures = []
    if base_mismatches:
        failures.append("legacy base triggers not reproduced")
    if not schema_ok:
        failures.append("schema keys missing")
    us = next((r for r in recheck_rows if r["region"] == "United_States_Policy_Tech"), None)
    me = next((r for r in recheck_rows if r["region"] == "Middle_East"), None)
    if not us or not us["needs_human_review_after"]:
        failures.append("US_Policy_Tech expected needs_human_review=true (VAL-20261214-01)")
    if not me or not me["needs_human_review_after"]:
        failures.append("Middle_East expected needs_human_review=true (VAL-20261214-01)")
    if failures:
        print(f"\nFAIL: {'; '.join(failures)}")
        sys.exit(1)
    print("\nPASS")


if __name__ == "__main__":
    main()
