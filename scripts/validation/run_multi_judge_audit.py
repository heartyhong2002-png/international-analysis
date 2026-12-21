"""Orthogonal Multi-Judge Validation Audit Runner (VALIDATION_PLAN.md §10.4).

Runs the 3-judge orthogonal validation suite + presiding judge sequentially on 16GB RAM:
  1. tev1:latest         -> alert stage verdict (formula alert masked)
  2. gemma2:9b           -> claim-level evidence grounding (factuality only)
  3. nemotron-3-nano:4b  -> inference & leap critic (overstatement/leap only)
  (--nim-escalate) NVIDIA NIM -> optional 2nd-stage deep audit for flagged rows
  4. mistral:7b          -> presiding judge (sees the NIM verdict; advisory only)

Evaluates T1-T10 human-review triggers without majority-vote averaging or auto-accept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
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
DEFAULT_INPUT = ROOT / "data" / "signal_gap" / "signal_gap_analysis.json"
DEFAULT_OUTPUT = ROOT / "data" / "validation" / "multi_judge_audit_latest.json"

OLLAMA_BASE = "http://localhost:11434"
SYSTEMONE_URL = f"{OLLAMA_BASE}/v1/systemone"
CHAT_URL = f"{OLLAMA_BASE}/api/chat"
DEFAULT_CRITIC_MODEL = os.getenv("CRITIC_MODEL", "nemotron-3-nano:4b")
DEFAULT_JUDGE_MODEL = os.getenv("JUDGE_MODEL", "mistral:7b")
NVIDIA_NIM_CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NIM_MODEL = os.getenv("NVIDIA_NIM_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")

STAGE_OPTIONS = {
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

STAGE_RANK = {"NORMAL": 0, "WATCH": 1, "WARNING": 2, "CRITICAL": 3, "INSUFFICIENT_EVIDENCE": -1}
FACT_WORST_ORDER = {"unsupported": 3, "unverifiable_source_missing": 2, "partial": 1, "supported": 0}
VALID_FACT_VERDICTS = set(FACT_WORST_ORDER.keys())
VALID_INFERENCE_VERDICTS = {"supported", "overstated", "insufficient"}
VALID_RECOMMENDED_DECISIONS = {"accept_candidate", "revise_candidate", "reject_candidate"}


def _load_env_var(name: str) -> str:
    val = os.getenv(name, "").strip()
    if val:
        return val
    env_file = ROOT / ".env"
    if env_file.exists():
        for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    return ""


def _post_json(
    url: str,
    payload: dict[str, Any],
    timeout: int = 180,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    started = time.perf_counter()
    with urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["_latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return data


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
    if "```" in cleaned:
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
        if match:
            cleaned = match.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in model output")
    return json.loads(cleaned[start : end + 1])


def _unload_model(model: str) -> None:
    """Explicitly release a loaded Ollama model from memory before the next model."""
    for url, payload in (
        (CHAT_URL, {"model": model, "keep_alive": 0, "messages": []}),
        (f"{OLLAMA_BASE}/api/generate", {"model": model, "keep_alive": 0}),
    ):
        try:
            _post_json(url, payload, timeout=15)
            return
        except Exception:
            continue


def _call_chat_json(
    model: str,
    system_prompt: str,
    user_prompt: str,
    validator,
    max_retries: int = 1,
    keep_alive: str | int = "15s",
) -> tuple[dict[str, Any] | None, str | None, str | None, float]:
    total_ms = 0.0
    last_err: str | None = None
    err_kind: str | None = None
    for _ in range(max_retries + 1):
        payload = {
            "model": model,
            "stream": False,
            "keep_alive": keep_alive,
            "options": {"num_ctx": 4096, "temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = _post_json(CHAT_URL, payload, timeout=240)
            total_ms += resp.get("_latency_ms", 0.0)
            content = resp.get("message", {}).get("content", "")
            parsed = _extract_json_object(content)
            validated = validator(parsed)
            return validated, None, None, round(total_ms, 1)
        except (ValueError, json.JSONDecodeError) as exc:
            err_kind = "schema_error"
            last_err = str(exc)
        except Exception as exc:
            err_kind = "call_error"
            last_err = str(exc)
            time.sleep(2.0)
    return None, err_kind, last_err, round(total_ms, 1)


def run_tev1_stage(item: dict[str, Any], keep_alive: str | int = "15s") -> dict[str, Any]:
    """Evaluate alert stage ONLY. Formula alert_level is strictly masked."""
    state = {
        "risk_signal_score": item.get("risk_signal_score") or 0.0,
        "evidence_coverage": round((item.get("evidence_coverage") or 0.0) / 100.0, 2),
        "source_diversity": item.get("source_diversity") or 0,
        "signal_gap_score": round((item.get("signal_gap_score") or 0.0) / 100.0, 2),
        "source_item_count": item.get("source_item_count") or 0,
        "evidence_count": len(item.get("evidence_phrases") or []),
    }
    payload = {
        "model": "tev1:latest",
        "state": state,
        "keep_alive": keep_alive,
        "options": {"num_ctx": 2048},
        "questions": {
            "alert_status": {
                "type": "choice",
                "instructions": "Which alert status best matches the structured risk state?",
                "criteria": STAGE_OPTIONS,
            }
        },
    }
    try:
        res = _post_json(SYSTEMONE_URL, payload, timeout=180)
        ans = res["answers"]["alert_status"]
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": "tev1:latest",
            "input_snapshot_id": item["snapshot_id"],
            "stage_verdict": ans.get("choice"),
            "confidence": ans.get("confidence"),
            "probabilities": ans.get("probabilities", {}),
            "basis_fields": list(state.keys()),
            "latency_ms": res.get("_latency_ms"),
            "status": "ok",
        }
    except Exception as exc:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": "tev1:latest",
            "input_snapshot_id": item["snapshot_id"],
            "stage_verdict": None,
            "status": "error",
            "error": str(exc),
        }


def _validate_gemma(obj: dict[str, Any]) -> dict[str, Any]:
    claims = obj.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("Missing non-empty 'claims' list")
    cleaned = []
    for idx, c in enumerate(claims, 1):
        verdict = str(c.get("fact_verdict", "")).strip()
        if verdict not in VALID_FACT_VERDICTS:
            raise ValueError(f"Invalid fact_verdict: {verdict}")
        cleaned.append({
            "id": str(c.get("id") or f"E-{idx:02d}"),
            "fact_verdict": verdict,
            "matched_span": str(c.get("matched_span", ""))[:200],
            "gap_type": str(c.get("gap_type", "none")),
        })
    return {"claims": cleaned}


def run_gemma_grounding(item: dict[str, Any], keep_alive: str | int = "15s") -> dict[str, Any]:
    """Evaluate claim-level evidence grounding ONLY. No alert stage or leap check."""
    evidence = item.get("evidence_phrases") or []
    if not evidence:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": "gemma2:9b",
            "input_snapshot_id": item["snapshot_id"],
            "claims": [
                {
                    "id": "E-01",
                    "fact_verdict": "unverifiable_source_missing",
                    "matched_span": "",
                    "gap_type": "missing_evidence",
                }
            ],
            "worst_verdict": "unverifiable_source_missing",
            "latency_ms": 0.0,
            "status": "ok",
        }
    ev_lines = "\n".join(f"- E-{i:02d}: {txt}" for i, txt in enumerate(evidence, 1))
    claim_text = item.get("narrative_differences_en") or item.get("narrative_differences") or ""
    system_prompt = (
        "You are a strict evidence-grounding auditor. Judge ONLY whether each cited evidence snippet "
        "actually supports the regional claim/summary (entity match, topic match, modality match). "
        "Do NOT judge alert severity or geopolitical policy. "
        "Allowed fact_verdict values: supported, partial, unsupported, unverifiable_source_missing. "
        "Return ONLY valid JSON: "
        '{"claims":[{"id":"E-01","fact_verdict":"...","matched_span":"...","gap_type":"..."}]}'
    )
    user_prompt = (
        f"Region: {item['region']}\n"
        f"Claim Summary:\n{claim_text}\n\n"
        f"Cited Evidence Snippets:\n{ev_lines}\n\n"
        "Output JSON only."
    )
    parsed, err_kind, err, ms = _call_chat_json(
        "gemma2:9b", system_prompt, user_prompt, _validate_gemma, keep_alive=keep_alive
    )
    if parsed is None:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": "gemma2:9b",
            "input_snapshot_id": item["snapshot_id"],
            "claims": [],
            "worst_verdict": None,
            "latency_ms": ms,
            "status": err_kind or "schema_error",
            "error": err,
        }
    worst = max(parsed["claims"], key=lambda c: FACT_WORST_ORDER[c["fact_verdict"]])["fact_verdict"]
    return {
        "alert_id": item["alert_id"],
        "schema_version": "v1",
        "model_id": "gemma2:9b",
        "input_snapshot_id": item["snapshot_id"],
        "claims": parsed["claims"],
        "worst_verdict": worst,
        "latency_ms": ms,
        "status": "ok",
    }


def _validate_deepseek(obj: dict[str, Any]) -> dict[str, Any]:
    verdict = str(obj.get("inference_verdict", "")).strip()
    if verdict not in VALID_INFERENCE_VERDICTS:
        raise ValueError(f"Invalid inference_verdict: {verdict}")
    return {
        "inference_verdict": verdict,
        "leap_type": str(obj.get("leap_type", "none")),
        "cited_evidence_ids": [str(x) for x in (obj.get("cited_evidence_ids") or [])],
        "note": str(obj.get("note", ""))[:300],
    }


def run_deepseek_critic(
    item: dict[str, Any],
    keep_alive: str | int = "15s",
    model_id: str = DEFAULT_CRITIC_MODEL,
) -> dict[str, Any]:
    """Evaluate inference leaps / overstatement ONLY. Does not re-judge raw truth."""
    evidence = item.get("evidence_phrases") or []
    ev_lines = (
        "\n".join(f"- E-{i:02d}: {txt}" for i, txt in enumerate(evidence, 1))
        if evidence
        else "- E-01: (NO EVIDENCE PHRASES PROVIDED)"
    )
    claim_text = item.get("narrative_differences_en") or item.get("narrative_differences") or ""
    system_prompt = (
        "You are an adversarial inference & leap critic. Given the issued alert stage, summary, "
        "and evidence snippets, judge ONLY whether the conclusion overstates or makes an unjustified "
        "causal/scope leap beyond the evidence (e.g., jumping from domestic/routine news to supply-chain disruption). "
        "Allowed inference_verdict: supported, overstated, insufficient. "
        "Return ONLY valid JSON: "
        '{"inference_verdict":"...","leap_type":"none|causal_leap|scope_leap|missing_bridge","cited_evidence_ids":["E-01"],"note":"..."}'
    )
    user_prompt = (
        f"Region: {item['region']}\n"
        f"Issued Alert Stage: {item['formula_alert_en']} ({item.get('alert_level')})\n"
        f"Summary:\n{claim_text}\n\n"
        f"Evidence:\n{ev_lines}\n\n"
        "Output JSON only."
    )
    parsed, err_kind, err, ms = _call_chat_json(
        model_id, system_prompt, user_prompt, _validate_deepseek, keep_alive=keep_alive
    )
    if parsed is None:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": model_id,
            "input_snapshot_id": item["snapshot_id"],
            "inference_verdict": None,
            "latency_ms": ms,
            "status": err_kind or "schema_error",
            "error": err,
        }
    return {
        "alert_id": item["alert_id"],
        "schema_version": "v1",
        "model_id": model_id,
        "input_snapshot_id": item["snapshot_id"],
        **parsed,
        "latency_ms": ms,
        "status": "ok",
    }


def _validate_presiding_judge(obj: dict[str, Any]) -> dict[str, Any]:
    rec = str(obj.get("recommended_decision", "")).strip()
    if rec not in VALID_RECOMMENDED_DECISIONS:
        raise ValueError(f"Invalid recommended_decision: {rec}")
    return {
        "recommended_decision": rec,
        "key_dispute": str(obj.get("key_dispute", ""))[:300],
        "ruling_rationale": str(obj.get("ruling_rationale", ""))[:500],
    }


def run_presiding_judge(
    item: dict[str, Any],
    tev1_res: dict[str, Any],
    gemma_res: dict[str, Any],
    critic_res: dict[str, Any],
    gov_eval: dict[str, Any],
    nim_res: dict[str, Any] | None = None,
    keep_alive: str | int = "15s",
    model_id: str = DEFAULT_JUDGE_MODEL,
) -> dict[str, Any]:
    """Synthesize the orthogonal judges (+ optional NIM 2nd-stage) into an advisory draft for human Stage 2 review."""
    evidence = item.get("evidence_phrases") or []
    ev_lines = (
        "\n".join(f"- E-{i:02d}: {txt}" for i, txt in enumerate(evidence[:6], 1))
        if evidence
        else "- E-01: (NO EVIDENCE PHRASES PROVIDED)"
    )
    claim_text = item.get("korean_briefing") or item.get("narrative_differences") or ""
    if nim_res and nim_res.get("status") == "ok":
        nim_line = (
            f"Juror 4 (NIM 2nd-stage deep audit): fact={nim_res.get('fact_verdict')} | "
            f"inference={nim_res.get('inference_verdict')} | leap={nim_res.get('leap_type')} | "
            f"note={str(nim_res.get('note', ''))[:180]}"
        )
        nim_rule = (
            "- The NIM 2nd-stage verdict (Juror 4) is a senior deep-audit opinion: if it flags "
            "'overstated' or 'insufficient', explicitly weigh it in the ruling_rationale and "
            "never recommend accept_candidate without addressing it.\n"
        )
    else:
        nim_status = (nim_res or {}).get("status") or "not_run"
        nim_line = f"Juror 4 (NIM 2nd-stage deep audit): NOT AVAILABLE (status={nim_status})"
        nim_rule = ""
    system_prompt = (
        "You are an independent Presiding Judge (재판관) reviewing an early-warning alert audit. "
        "You DO NOT have final authority (humans decide); you synthesize the jurors' orthogonal verdicts "
        "and governance triggers into a concise advisory ruling in Korean.\n"
        "Allowed recommended_decision: accept_candidate, revise_candidate, reject_candidate.\n"
        "Rules:\n"
        "- If Gemma worst_verdict is 'unsupported' or 'unverifiable_source_missing', NEVER recommend accept_candidate.\n"
        f"{nim_rule}"
        "- Return ONLY valid JSON: "
        '{"recommended_decision":"...","key_dispute":"한국어 쟁점 요약 (1문장)","ruling_rationale":"한국어 판결문 초안 (2~3문장)"}'
    )
    user_prompt = (
        f"Region: {item['region']}\n"
        f"Formula Alert: {item['formula_alert_en']} ({item.get('alert_level')})\n"
        f"Summary:\n{claim_text}\n\n"
        f"Evidence:\n{ev_lines}\n\n"
        f"Juror 1 (tev1 stage_verdict): {tev1_res.get('stage_verdict')}\n"
        f"Juror 2 (Gemma2 factuality worst_verdict): {gemma_res.get('worst_verdict')}\n"
        f"Juror 3 (Critic inference_verdict): {critic_res.get('inference_verdict')} | note={critic_res.get('note', '')[:180]}\n"
        f"{nim_line}\n"
        f"Governance Triggers: {gov_eval.get('triggers')} | invalidated_by_unsupported_fact={gov_eval.get('invalidated_by_unsupported_fact')}\n\n"
        "Output JSON only."
    )
    parsed, err_kind, err, ms = _call_chat_json(
        model_id, system_prompt, user_prompt, _validate_presiding_judge, keep_alive=keep_alive
    )
    if parsed is None:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": model_id,
            "input_snapshot_id": item["snapshot_id"],
            "recommended_decision": None,
            "latency_ms": ms,
            "status": err_kind or "call_error",
            "error": err,
        }
    return {
        "alert_id": item["alert_id"],
        "schema_version": "v1",
        "model_id": model_id,
        "input_snapshot_id": item["snapshot_id"],
        **parsed,
        "latency_ms": ms,
        "status": "ok",
    }


def _validate_nim_escalation(obj: dict[str, Any]) -> dict[str, Any]:
    fact_v = str(obj.get("fact_verdict", "")).strip()
    inf_v = str(obj.get("inference_verdict", "")).strip()
    if fact_v not in VALID_FACT_VERDICTS:
        raise ValueError(f"Invalid NIM fact_verdict: {fact_v}")
    if inf_v not in VALID_INFERENCE_VERDICTS:
        raise ValueError(f"Invalid NIM inference_verdict: {inf_v}")
    return {
        "fact_verdict": fact_v,
        "inference_verdict": inf_v,
        "leap_type": str(obj.get("leap_type", "none")),
        "cited_evidence_ids": [str(x) for x in (obj.get("cited_evidence_ids") or [])],
        "note": str(obj.get("note", ""))[:400],
    }


def run_nim_escalation(
    item: dict[str, Any],
    api_key: str,
    model_id: str = DEFAULT_NIM_MODEL,
) -> dict[str, Any]:
    """Optional Stage-2 deep audit via NVIDIA NIM for flagged items (never auto-accepts)."""
    evidence = item.get("evidence_phrases") or []
    ev_lines = (
        "\n".join(f"- E-{i:02d}: {txt}" for i, txt in enumerate(evidence, 1))
        if evidence
        else "- E-01: (NO EVIDENCE PHRASES PROVIDED)"
    )
    claim_text = item.get("narrative_differences_en") or item.get("narrative_differences") or ""
    system_prompt = (
        "You are a senior second-stage geopolitical risk auditor. Given the issued alert stage, "
        "summary, and evidence snippets, evaluate BOTH factual grounding and inference leap risk. "
        "Allowed fact_verdict: supported, partial, unsupported, unverifiable_source_missing. "
        "Allowed inference_verdict: supported, overstated, insufficient. "
        "Return ONLY valid JSON: "
        '{"fact_verdict":"...","inference_verdict":"...","leap_type":"none|causal_leap|scope_leap|missing_bridge","cited_evidence_ids":["E-01"],"note":"..."}'
    )
    user_prompt = (
        f"Region: {item['region']}\n"
        f"Issued Alert Stage: {item['formula_alert_en']} ({item.get('alert_level')})\n"
        f"Summary:\n{claim_text}\n\n"
        f"Evidence:\n{ev_lines}\n\n"
        "Output JSON only."
    )
    payload = {
        "model": model_id,
        "temperature": 0.1,
        "max_tokens": 1024,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        resp = _post_json(
            NVIDIA_NIM_CHAT_URL,
            payload,
            timeout=120,
            extra_headers={"Authorization": f"Bearer {api_key}"},
        )
        content = resp["choices"][0]["message"]["content"]
        parsed = _validate_nim_escalation(_extract_json_object(content))
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": model_id,
            "input_snapshot_id": item["snapshot_id"],
            **parsed,
            "latency_ms": resp.get("_latency_ms", 0.0),
            "status": "ok",
        }
    except Exception as exc:
        return {
            "alert_id": item["alert_id"],
            "schema_version": "v1",
            "model_id": model_id,
            "input_snapshot_id": item["snapshot_id"],
            "status": "call_error",
            "error": str(exc)[:300],
        }


def derive_rule_recommended_decision(
    gemma_worst: str | None,
    triggers: list[str],
) -> str:
    """Deterministically derive an advisory recommendation from T1-T8 triggers (KPI only; never auto-accepts)."""
    if gemma_worst == "unsupported":
        return "reject_candidate"
    substantive = {"T2", "T3", "T4", "T5", "T6", "SCHEMA_OR_CALL_ERROR"}
    if any(t in substantive for t in triggers):
        return "revise_candidate"
    return "accept_candidate"


def should_escalate_to_nim(row: dict[str, Any]) -> tuple[bool, str]:
    """Low-cost filter: avoid external NIM calls when gemma2 already invalidated or flagged missing evidence."""
    gov = row.get("governance") or {}
    if not gov.get("needs_human_review"):
        return False, "no_human_review_trigger"
    triggers = set(gov.get("triggers") or [])
    gemma_worst = (row.get("gemma2") or {}).get("worst_verdict")
    critic_verdict = (row.get("deepseek_r1") or {}).get("inference_verdict")
    if (
        gemma_worst in {"unsupported", "unverifiable_source_missing"}
        and "SCHEMA_OR_CALL_ERROR" not in triggers
    ):
        return (
            False,
            f"skipped_by_gemma_filter(gemma2={gemma_worst}, critic={critic_verdict})",
        )
    return True, "eligible"


def evaluate_triggers(
    formula_en: str,
    tev1_res: dict[str, Any],
    gemma_res: dict[str, Any],
    deepseek_res: dict[str, Any],
    nim_res: dict[str, Any] | None = None,
    judge_rec: str | None = None,
) -> dict[str, Any]:
    """Evaluate T1-T6 (+SCHEMA_OR_CALL_ERROR) plus optional T9/T10 escalation triggers.

    T9/T10 inputs (NIM escalation result, presiding judge recommendation) are only
    available after those stages run, so they are optional: when omitted the result
    matches the legacy T1-T8-only behavior.

    NOTE (VALIDATION_PLAN §10.4.4 기준): NIM/judge verdicts are reflected in
    `triggers` only. `rule_recommended_decision` (KPI rollup value) intentionally
    stays derived from T1-T8-equivalent conditions so `rule_vs_judge_kpi` numbers
    remain comparable across audit runs — mismatch surfacing is T10's job.
    """
    triggers: list[str] = []
    tev1_stage = tev1_res.get("stage_verdict")
    gemma_worst = gemma_res.get("worst_verdict")
    ds_verdict = deepseek_res.get("inference_verdict")

    if tev1_res.get("status") != "ok" or gemma_res.get("status") != "ok" or deepseek_res.get("status") != "ok":
        triggers.append("SCHEMA_OR_CALL_ERROR")

    if tev1_stage and tev1_stage != formula_en:
        triggers.append("T1")
    if gemma_worst in {"unsupported", "unverifiable_source_missing"}:
        triggers.append("T2")

    is_warning_plus = (
        STAGE_RANK.get(formula_en, -1) >= STAGE_RANK["WARNING"]
        or STAGE_RANK.get(tev1_stage or "", -1) >= STAGE_RANK["WARNING"]
    )
    if is_warning_plus and gemma_worst == "partial":
        triggers.append("T3")

    invalidated_by_fact = gemma_worst == "unsupported"
    if is_warning_plus and ds_verdict in {"overstated", "insufficient"} and not invalidated_by_fact:
        triggers.append("T4")
    if gemma_worst and ds_verdict and gemma_worst != "supported" and ds_verdict != "supported":
        triggers.append("T5")
    if tev1_stage == "INSUFFICIENT_EVIDENCE":
        triggers.append("T6")

    only_normal_watch_diff = (
        triggers == ["T1"]
        and {formula_en, tev1_stage} == {"NORMAL", "WATCH"}
        and gemma_worst == "supported"
        and ds_verdict == "supported"
    )

    rule_rec = derive_rule_recommended_decision(gemma_worst, triggers)

    # T9: NIM 2nd-stage audit flagged a defective verdict (needs human review).
    # Gemma INVALIDATED (unsupported/unverifiable_source_missing)인 경우 NIM 판정을 무시한다:
    # 이미 T2로 강제 검수 대상이며, 근거 기반이 무효화된 주장에 대한 NIM 2차 판정은
    # INVALIDATED 규칙과 이중 규칙을 만들어 충돌만 일으키므로(should_escalate_to_nim도
    # 동일 기준으로 NIM 호출 자체를 스킵).
    if (
        nim_res is not None
        and nim_res.get("status") == "ok"
        and nim_res.get("inference_verdict") in {"overstated", "insufficient"}
        and gemma_worst not in {"unsupported", "unverifiable_source_missing"}
    ):
        triggers.append("T9")

    # T10: rule rollup vs presiding judge recommendation mismatch -> human audit.
    # KPI(rule_vs_judge_kpi)와 별개로 검수 지정만 추가한다(§10.4.4 "불일치는 오류 확정이
    # 아니라 감사 지정").
    if judge_rec in VALID_RECOMMENDED_DECISIONS and judge_rec != rule_rec:
        triggers.append("T10")

    return {
        "triggers": triggers,
        "needs_human_review": bool(triggers),
        "priority": "low" if only_normal_watch_diff else ("high" if triggers else "normal"),
        "invalidated_by_unsupported_fact": invalidated_by_fact,
        "rule_recommended_decision": rule_rec,
        "auto_accept": False,
    }


def apply_escalation_triggers(row: dict[str, Any]) -> None:
    """Fold NIM 2nd-stage verdict (T9) and judge-vs-rule mismatch (T10) into an existing row.

    Called after the presiding judge and optional NIM escalation stages have attached
    their results. Base T1-T8 triggers (incl. T8 random sample) already present in
    row["governance"]["triggers"] are preserved. Adds region-level
    `nim_escalated_verdict` / `judge_recommended_decision` fields alongside the
    existing governance schema.
    """
    gov = row["governance"]
    nim = row.get("nim_escalation") or {}
    judge_rec = (row.get("presiding_judge") or {}).get("recommended_decision")
    eval2 = evaluate_triggers(
        row["formula_alert_en"],
        row["tev1"],
        row["gemma2"],
        row["deepseek_r1"],
        nim_res=nim,
        judge_rec=judge_rec,
    )
    gov["triggers"] = list(dict.fromkeys(list(gov["triggers"]) + eval2["triggers"]))
    gov["needs_human_review"] = bool(gov["triggers"])
    gov["nim_escalated_verdict"] = (
        nim.get("inference_verdict") if nim.get("status") == "ok" else None
    )
    gov["judge_recommended_decision"] = judge_rec


def main() -> None:
    parser = argparse.ArgumentParser(description="Run §10.4 Multi-Judge Orthogonal Audit.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--regions", type=str, default="", help="Comma-separated region keys to audit.")
    parser.add_argument("--critic-model", type=str, default=DEFAULT_CRITIC_MODEL, help="Ollama critic model ID.")
    parser.add_argument("--judge-model", type=str, default=DEFAULT_JUDGE_MODEL, help="Ollama presiding judge model ID.")
    parser.add_argument("--skip-judge", action="store_true", help="Skip the presiding judge synthesis step.")
    parser.add_argument("--nim-escalate", action="store_true", help="Escalate flagged rows to NVIDIA NIM.")
    parser.add_argument("--nim-model", type=str, default=DEFAULT_NIM_MODEL, help="NVIDIA NIM model ID.")
    args = parser.parse_args()

    raw = json.loads(args.input.read_text(encoding="utf-8"))
    selected = {r.strip() for r in args.regions.split(",") if r.strip()} if args.regions else None

    items: list[dict[str, Any]] = []
    for region, body in raw.items():
        if selected and region not in selected:
            continue
        snap_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
        items.append({
            **body,
            "region": region,
            "alert_id": f"SG-{region}",
            "snapshot_id": snap_hash,
            "formula_alert_en": KO_TO_EN_ALERT.get(body.get("alert_level", ""), "INSUFFICIENT_EVIDENCE"),
        })

    # Sequential per-model execution to keep peak RAM <= ~5.4GB on 16GB systems
    tev1_results = {it["region"]: run_tev1_stage(it, keep_alive="15s") for it in items}
    _unload_model("tev1:latest")
    gemma_results = {it["region"]: run_gemma_grounding(it, keep_alive="15s") for it in items}
    _unload_model("gemma2:9b")
    deepseek_results = {
        it["region"]: run_deepseek_critic(it, keep_alive="15s", model_id=args.critic_model)
        for it in items
    }
    _unload_model(args.critic_model)

    audit_rows: list[dict[str, Any]] = []
    all_pass_indices: list[int] = []
    for idx, it in enumerate(items):
        reg = it["region"]
        t_eval = evaluate_triggers(
            it["formula_alert_en"],
            tev1_results[reg],
            gemma_results[reg],
            deepseek_results[reg],
        )
        if not t_eval["triggers"]:
            all_pass_indices.append(idx)
        audit_rows.append({
            "alert_id": it["alert_id"],
            "region": reg,
            "formula_alert_ko": it.get("alert_level"),
            "formula_alert_en": it["formula_alert_en"],
            "risk_signal_score": it.get("risk_signal_score"),
            "tev1": tev1_results[reg],
            "gemma2": gemma_results[reg],
            "deepseek_r1": deepseek_results[reg],
            "governance": t_eval,
        })

    # T8: Random >=15% sample of all-pass items
    if all_pass_indices:
        k = max(1, round(len(all_pass_indices) * 0.15))
        for idx in random.Random(20261114).sample(all_pass_indices, min(k, len(all_pass_indices))):
            audit_rows[idx]["governance"]["triggers"].append("T8")
            audit_rows[idx]["governance"]["needs_human_review"] = True
            audit_rows[idx]["governance"]["random_audit_sample"] = True

    # NIM 2nd-stage escalation runs BEFORE the presiding judge so the judge can see
    # the deep-audit verdict in its prompt (VAL-20261210-06). NIM only depends on
    # base triggers (T1-T8), not on the judge result.
    if args.nim_escalate:
        nim_key = _load_env_var("NVIDIA_API_KEY")
        if not nim_key:
            print("[WARN] --nim-escalate requested, but NVIDIA_API_KEY is not set. Skipping NIM escalation.")
        else:
            item_by_region = {it["region"]: it for it in items}
            for row in audit_rows:
                eligible, reason = should_escalate_to_nim(row)
                if eligible:
                    row["nim_escalation"] = run_nim_escalation(
                        item_by_region[row["region"]],
                        api_key=nim_key,
                        model_id=args.nim_model,
                    )
                elif row["governance"]["needs_human_review"]:
                    row["nim_escalation"] = {
                        "alert_id": row["alert_id"],
                        "schema_version": "v1",
                        "model_id": args.nim_model,
                        "status": "skipped_by_gemma_filter",
                        "reason": reason,
                    }

    if not args.skip_judge:
        item_by_region = {it["region"]: it for it in items}
        for row in audit_rows:
            reg = row["region"]
            row["presiding_judge"] = run_presiding_judge(
                item_by_region[reg],
                row["tev1"],
                row["gemma2"],
                row["deepseek_r1"],
                row["governance"],
                nim_res=row.get("nim_escalation"),
                keep_alive="15s",
                model_id=args.judge_model,
            )
        _unload_model(args.judge_model)

    # T9/T10: fold NIM 2nd-stage verdict and judge-vs-rule mismatch into governance
    # (requires presiding judge and optional NIM results to be attached first).
    for row in audit_rows:
        apply_escalation_triggers(row)

    disagreements: list[dict[str, Any]] = []
    compared_count = 0
    for r in audit_rows:
        rule_rec = r["governance"].get("rule_recommended_decision")
        judge_rec = (r.get("presiding_judge") or {}).get("recommended_decision")
        if rule_rec and judge_rec:
            compared_count += 1
            if rule_rec != judge_rec:
                disagreements.append({
                    "region": r["region"],
                    "rule_recommended_decision": rule_rec,
                    "judge_recommended_decision": judge_rec,
                })

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": "multi_judge_audit_v1",
        "source_file": str(args.input),
        "total_audited": len(audit_rows),
        "needs_human_review_count": sum(1 for r in audit_rows if r["governance"]["needs_human_review"]),
        "rule_vs_judge_kpi": {
            "compared_count": compared_count,
            "agreement_count": compared_count - len(disagreements),
            "disagreement_count": len(disagreements),
            "disagreements": disagreements,
        },
        "results": audit_rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"=== §10.4 Multi-Judge Orthogonal Audit ({len(audit_rows)} regions) ===")
    for r in audit_rows:
        gov = r["governance"]
        print(
            f"- {r['region']:28s} | Formula={r['formula_alert_en']:21s} | "
            f"tev1={str(r['tev1'].get('stage_verdict')):21s} | "
            f"Gemma={str(r['gemma2'].get('worst_verdict')):26s} | "
            f"Critic={str(r['deepseek_r1'].get('inference_verdict')):12s} | "
            f"Judge={str((r.get('presiding_judge') or {}).get('recommended_decision')):16s} | "
            f"Triggers={gov['triggers']}"
        )
    print(f"\nSaved audit report to: {args.output}")


if __name__ == "__main__":
    main()
