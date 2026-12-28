#!/usr/bin/env python3
"""Cloud orchestration controller for the autonomous documentary brain.

A project manifest is the state-machine input. Each stage writes evidence and
review artifacts. Model output is never treated as verified fact or a licensed
asset. Critical evidence/rights failures block final publishing automatically.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.free_model_brain import FreeModelBrain
from tools.source_verification import fetch_source, verify_claims_with_brain
from tools.documentary_output_qc import run_documentary_qc

STAGE_ROLES = {
    "story_outline": ("story_editor", "Evaluate the story architecture and return JSON keys: decision, strengths, weaknesses, structural_gaps, recommended_changes, factual_risks, originality_risks, acceptance_tests."),
    "script": ("script_editor", "Review the script and return JSON keys: decision, revised_script, material_claims, change_log, unsupported_or_unclear_claims, retention_risks, acceptance_tests. Do not add facts or quotations. Preserve citations and caveats."),
    "visual_plan": ("visual_director", "Review the visual plan and return JSON keys: decision, revised_visual_plan, scenes (array), asset_search_queries, rights_requirements, continuity_risks, acceptance_tests. Every proposed new asset must have rights_status='not_verified' until independently documented."),
    "audio_plan": ("sound_editor", "Review the audio plan and return JSON keys: decision, revised_audio_plan, mix_targets, narration_risks, sound_design_notes, acceptance_tests."),
}

def safe_project_path(root: Path, value: str | None) -> Path | None:
    if not value:
        return None
    candidate = (root / value).resolve()
    root = root.resolve()
    if root != candidate and root not in candidate.parents:
        raise ValueError(f"Project path escapes workspace root: {value}")
    return candidate

def _read_text(path: Path | None, limit: int = 60_000) -> str | None:
    if not path or not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")[:limit]

def _read_json(path: Path | None, default=None):
    if not path or not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))

def _save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)

def _split_text(text: str, max_chars: int, overlap: int = 180) -> list[str]:
    value = (text or "").strip()
    if not value:
        return []
    chunks = []
    start = 0
    while start < len(value):
        end = min(len(value), start + max_chars)
        if end < len(value):
            boundary = max(value.rfind("\\n", start + int(max_chars * 0.6), end),
                           value.rfind(". ", start + int(max_chars * 0.6), end),
                           value.rfind(" ", start + int(max_chars * 0.6), end))
            if boundary > start:
                end = boundary + 1
        chunk = value[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(value):
            break
        start = max(start + 1, end - overlap)
    return chunks


def extract_claims_from_script(script: str, brain: FreeModelBrain) -> dict:
    chunks = _split_text(script, max_chars=4200, overlap=200)
    all_claims = []
    seen_claims = set()
    omissions = []
    usage = []
    failed_chunks = []
    for chunk_index, chunk in enumerate(chunks, start=1):
        result = brain.call_json(
            "fact_checker",
            "Extract every material factual assertion requiring evidence checking from THIS SCRIPT SECTION. Include names, dates, quantities, causal claims, allegations, quotations, and statements about intent. Do not treat opinions, clearly labelled analysis or transitions as facts. Return JSON keys: claims (array of {claim_id, text, script_location, event_date_asserted, risk_level}), omitted_or_ambiguous_sections (array). Do not invent sources. Do not assume facts from adjacent sections.",
            {"script_section": chunk, "section_number": chunk_index, "section_count": len(chunks)},
            purpose="research",
            max_output_tokens=1600,
            temperature=0.05,
        )
        if result.usage:
            usage.append(result.usage)
        if result.status != "completed" or not result.data:
            failed_chunks.append({"section": chunk_index, "status": result.status, "error": result.error})
            continue
        omissions.extend(result.data.get("omitted_or_ambiguous_sections", [])[:10])
        for item in result.data.get("claims", []):
            if not isinstance(item, dict) or not str(item.get("text", "")).strip():
                continue
            claim_text = str(item["text"])[:1200]
            normalized = re.sub(r"\\W+", " ", claim_text.casefold()).strip()
            if normalized in seen_claims:
                continue
            seen_claims.add(normalized)
            all_claims.append({
                "claim_id": f"section_{chunk_index}_" + str(item.get("claim_id") or len(all_claims) + 1),
                "text": claim_text,
                "script_location": str(item.get("script_location") or f"Script section {chunk_index}")[:300],
                "event_date_asserted": item.get("event_date_asserted"),
                "risk_level": item.get("risk_level", "normal"),
                "source_ids": [],
            })
    status = "completed" if not failed_chunks else "partial_extraction" if all_claims else "provider_error"
    return {
        "status": status,
        "claims": all_claims,
        "sections_processed": len(chunks) - len(failed_chunks),
        "sections_total": len(chunks),
        "failed_sections": failed_chunks,
        "usage": usage,
        "omitted_or_ambiguous_sections": omissions[:50],
    }


def _merge_stage_reviews(stage: str, reviews: list[dict]) -> dict:
    successful = [item for item in reviews if item.get("status") == "completed" and isinstance(item.get("data"), dict)]
    if not successful:
        return {"decision": "blocked", "issues": ["No model section review completed."], "section_reviews": reviews}
    merged = {}
    list_keys = {
        "strengths", "weaknesses", "structural_gaps", "recommended_changes", "factual_risks",
        "originality_risks", "acceptance_tests", "material_claims", "change_log",
        "unsupported_or_unclear_claims", "retention_risks", "scenes", "asset_search_queries",
        "rights_requirements", "continuity_risks", "narration_risks", "sound_design_notes",
        "mix_targets", "issues", "risks",
    }
    for key in list_keys:
        values = []
        seen = set()
        for item in successful:
            raw = item["data"].get(key, [])
            if not isinstance(raw, list):
                continue
            for value in raw:
                marker = json.dumps(value, sort_keys=True, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
                if marker not in seen:
                    seen.add(marker)
                    values.append(value)
        if values:
            merged[key] = values
    text_keys = {"revised_script", "revised_visual_plan", "revised_audio_plan"}
    for key in text_keys:
        parts = [str(item["data"].get(key)).strip() for item in successful if item["data"].get(key)]
        if parts:
            merged[key] = "\\n\\n".join(parts)
    decisions = [str(item["data"].get("decision", "")).lower() for item in successful]
    if any(decision in {"block", "blocked", "reject", "rejected"} for decision in decisions):
        merged["decision"] = "blocked"
    elif any(decision in {"revise", "needs_revision", "major_changes"} for decision in decisions) or len(successful) != len(reviews):
        merged["decision"] = "revise"
    else:
        merged["decision"] = decisions[0] if decisions else "review"
    merged["section_count"] = len(reviews)
    merged["completed_sections"] = len(successful)
    merged["partial_review"] = len(successful) != len(reviews)
    merged["section_reviews"] = reviews
    return merged


def _stage_review(stage: str, text: str, context: dict, brain: FreeModelBrain, purpose: str) -> dict:
    role, task = STAGE_ROLES[stage]
    chunk_size = 4200 if stage == "script" else 6000
    chunks = _split_text(text, max_chars=chunk_size, overlap=160)
    compact_context = {
        "project_id": context.get("project_id"),
        "title": context.get("title"),
        "audience": context.get("audience"),
        "style": context.get("style"),
        "target_runtime_minutes": context.get("target_runtime_minutes"),
        "claim_verification_status": context.get("claim_verification_status"),
        "claims": context.get("claims", [])[:8],
        "source_register": [
            {key: source.get(key) for key in ("source_id", "title", "publication_date", "publisher_host", "source_type_hint")}
            for source in context.get("source_register", [])[:6]
        ],
    }
    section_reviews = []
    usage = []
    for index, chunk in enumerate(chunks, start=1):
        result = brain.call_json(
            role,
            task + " Review only the supplied artifact section. Preserve factual caveats and source references. Return the requested JSON fields for this section; do not invent context not supplied.",
            {"artifact_section": chunk, "section_number": index, "section_count": len(chunks), **compact_context},
            purpose=purpose,
            max_output_tokens=1300 if stage == "script" else 1100,
            temperature=0.15,
        )
        if result.usage:
            usage.append(result.usage)
        section_reviews.append({
            "section": index, "status": result.status,
            "data": result.data, "error": result.error, "usage": result.usage,
        })
    combined = _merge_stage_reviews(stage, section_reviews)
    status = "completed" if combined.get("completed_sections") == len(chunks) else "partial_review" if combined.get("completed_sections") else "local_model_unavailable"
    return {
        "stage": stage,
        "status": status,
        "enabled": True,
        "review": combined,
        "error": None if status == "completed" else "One or more artifact sections could not be reviewed.",
        "usage": usage,
    }

def create_improvement_plan(results: dict, brain: FreeModelBrain) -> dict:
    task = (
        "Convert the run evidence into an autonomous repair and learning plan. Return JSON keys: "
        "priority_findings, hypotheses, repair_actions, benchmark_plan, rollback_plan, blocked_actions. "
        "Allowed repair action types only: research_more, fetch_primary_source, recheck_claim, "
        "revise_script_candidate, revise_visual_plan, revise_audio_plan, rerun_output_qc, "
        "add_regression_test, create_code_patch_proposal, hold_for_missing_evidence. "
        "Each action must state its target, why it is needed, the measurable acceptance test, and "
        "rollback. Never recommend bypassing factual, rights, security, privacy or budget controls."
    )
    result = brain.call_json(
        "self_improvement_engineer", task, results,
        purpose="research", max_output_tokens=5000, temperature=0.1
    )
    if result.status != "completed" or not result.data:
        return {
            "status": result.status,
            "error": result.error,
            "repair_actions": [],
            "note": "No autonomous improvement proposal was accepted without a valid model result.",
        }
    allowed = {
        "research_more", "fetch_primary_source", "recheck_claim", "revise_script_candidate",
        "revise_visual_plan", "revise_audio_plan", "rerun_output_qc",
        "add_regression_test", "create_code_patch_proposal", "hold_for_missing_evidence",
    }
    actions = []
    for item in result.data.get("repair_actions", []):
        if not isinstance(item, dict) or item.get("type") not in allowed:
            continue
        if not item.get("acceptance_test") or not item.get("rollback"):
            continue
        actions.append(item)
    result.data["repair_actions"] = actions
    result.data["status"] = "proposal_ready" if actions else "no_validated_actions"
    result.data["usage"] = result.usage
    return result.data

def run_project(manifest_path: Path, workspace: Path | None = None) -> dict:
    workspace = (workspace or Path.cwd()).resolve()
    manifest_path = manifest_path.resolve()
    if workspace not in manifest_path.parents and manifest_path != workspace:
        raise ValueError("Project manifest must be inside the repository workspace.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    project_id = str(manifest.get("project_id") or manifest_path.parent.name)
    output_root = safe_project_path(workspace, manifest.get("output_dir") or f"reports/projects/{project_id}")
    output_root.mkdir(parents=True, exist_ok=True)
    brain = FreeModelBrain()
    report: dict[str, Any] = {
        "project_id": project_id,
        "title": manifest.get("title"),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "brain": brain.health(),
        "stages": {},
        "blockers": [],
        "warnings": [],
        "publishable": False,
    }

    # 1. Retrieve source material and persist metadata only; raw extracts stay in memory.
    sources, failures = [], []
    source_urls = manifest.get("source_urls", [])
    if not isinstance(source_urls, list):
        source_urls = []
    for url in source_urls[:40]:
        try:
            sources.append(fetch_source(str(url)))
        except Exception as exc:
            failures.append({"url": str(url), "error": f"{type(exc).__name__}: {str(exc)[:500]}"})
    report["stages"]["source_retrieval"] = {
        "status": "completed" if sources else "blocked",
        "sources_retrieved": len(sources),
        "failures": failures,
        "primary_or_official_candidates": sum(x["source_type_hint"] == "primary_or_official_candidate" for x in sources),
    }
    source_manifest = [{k: v for k, v in source.items() if k != "text"} for source in sources]
    _save_json(output_root / "source_register.json", {"sources": source_manifest, "failures": failures})

    # 2. Claim extraction or user-supplied claim register, then AI cross-check.
    claims_path = safe_project_path(workspace, manifest.get("claims_path"))
    claims_data = _read_json(claims_path, default=None)
    script_path = safe_project_path(workspace, manifest.get("script_path"))
    script = _read_text(script_path)
    if claims_data is None and script:
        claims_data = extract_claims_from_script(script, brain)
        _save_json(output_root / "extracted_claims.json", claims_data)
        claims = claims_data.get("claims", [])
        if claims_data.get("status") != "completed":
            report["blockers"].append("Script claim extraction was incomplete; unreviewed factual claims may remain.")
    elif isinstance(claims_data, dict):
        claims = claims_data.get("claims", [])
    elif isinstance(claims_data, list):
        claims = claims_data
    else:
        claims = []
    verification = verify_claims_with_brain(claims, sources, brain, purpose="research") if claims else {
        "status": "blocked_no_claims", "claim_reviews": [], "summary": "No script claims were available."
    }
    verification_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources_retrieved": len(sources),
        "source_failures": failures,
        "verification": verification,
    }
    verification_path = output_root / "source_verification.json"
    _save_json(verification_path, verification_report)
    report["stages"]["source_verification"] = {
        "status": verification.get("status"),
        "claim_count": verification.get("claim_count", len(claims)),
        "supported_claim_count": verification.get("supported_claim_count", 0),
        "blocked_claim_count": verification.get("blocked_claim_count", len(claims)),
        "output": str(verification_path),
    }
    if verification.get("status") != "reviewed_with_support":
        report["blockers"].append("Source-level claim verification did not clear every material claim.")

    # 3. Review each present planning/creative artifact with the specialist agent.
    context = {
        "project_id": project_id,
        "title": manifest.get("title"),
        "audience": manifest.get("audience", "United States"),
        "style": manifest.get("style", "investigative documentary"),
        "target_runtime_minutes": manifest.get("target_runtime_minutes", 25),
        "claim_verification_status": verification.get("status"),
        "claims": claims[:50],
        "source_register": source_manifest[:30],
    }
    artifact_map = {
        "story_outline": manifest.get("story_outline_path"),
        "script": manifest.get("script_path"),
        "visual_plan": manifest.get("visual_plan_path"),
        "audio_plan": manifest.get("audio_plan_path"),
    }
    stage_reviews = {}
    for stage, relative_path in artifact_map.items():
        path = safe_project_path(workspace, relative_path)
        artifact = _read_text(path)
        if not artifact:
            stage_reviews[stage] = {"stage": stage, "status": "not_supplied", "review": None}
            continue
        # Script/creative stages are charged to the production ledger, never the
        # research-only allocation. Other review work is also production activity.
        stage_reviews[stage] = _stage_review(stage, artifact, context, brain, purpose="production")
        review = stage_reviews[stage].get("review") or {}
        if stage_reviews[stage].get("status") != "completed":
            report["blockers"].append(f"{stage} AI review was incomplete or unavailable.")
        if review.get("partial_review"):
            report["blockers"].append(f"{stage} review did not cover every section.")
        if stage == "script" and review.get("revised_script"):
            candidate = str(review["revised_script"])
            if len(candidate) >= max(100, int(len(artifact) * 0.65)):
                candidate_path = output_root / "script_revision_candidate.md"
                candidate_path.write_text(candidate, encoding="utf-8")
                stage_reviews[stage]["candidate_path"] = str(candidate_path)
                stage_reviews[stage]["candidate_status"] = "awaiting_claim_reextraction_and_verification"
        if stage == "visual_plan" and isinstance(review.get("scenes"), list):
            _save_json(output_root / "visual_shotlist_candidate.json", {
                "scenes": review["scenes"],
                "rights_status": "not_verified",
                "note": "AI-created shotlist only; it does not establish that any asset exists or is licensed.",
            })
    report["stages"]["creative_reviews"] = stage_reviews

    # 4. Objective final-output QC. It is not skipped into a pass if the render is missing.
    media_path = safe_project_path(workspace, manifest.get("final_video_path"))
    subtitles = [safe_project_path(workspace, x) for x in manifest.get("subtitle_paths", [])]
    rights_path = safe_project_path(workspace, manifest.get("rights_ledger_path"))
    qc_path = output_root / "final_output_qc.json"
    if media_path:
        qc = run_documentary_qc(
            media_path,
            subtitle_paths=[x for x in subtitles if x],
            rights_ledger=rights_path,
            source_verification_path=verification_path,
            output_path=qc_path,
            require_subtitles=bool(manifest.get("require_subtitles", True)),
            deep_analysis=bool(manifest.get("deep_media_analysis", True)),
        )
        report["stages"]["final_output_qc"] = {
            "status": qc["status"], "publishable": qc["publishable"],
            "critical_count": qc["critical_count"], "major_count": qc["major_count"],
            "warning_count": qc["warning_count"], "output": str(qc_path),
        }
        if not qc["publishable"]:
            report["blockers"].append("Final documentary output did not pass all factual, rights and technical release gates.")
    else:
        report["stages"]["final_output_qc"] = {"status": "not_started_no_final_video"}
        report["blockers"].append("Final rendered video is not yet available for QC.")

    # 5. Brain-generated repair/learning plan with explicit measurable tests and rollback.
    improvement_input = {
        "project_id": project_id,
        "source_retrieval": report["stages"]["source_retrieval"],
        "source_verification": report["stages"]["source_verification"],
        "creative_reviews": {
            key: {"status": value.get("status"), "error": value.get("error"),
                  "decision": (value.get("review") or {}).get("decision"),
                  "issues": (value.get("review") or {}).get("issues", [])}
            for key, value in stage_reviews.items()
        },
        "final_output_qc": report["stages"]["final_output_qc"],
        "blockers": report["blockers"],
        "audience": manifest.get("audience", "United States"),
        "target_runtime_minutes": manifest.get("target_runtime_minutes", 25),
    }
    has_reviewable_inputs = bool(
        sources or claims or script
        or any(item.get("status") == "completed" for item in stage_reviews.values())
        or media_path
    )
    if has_reviewable_inputs:
        improvement = create_improvement_plan(improvement_input, brain)
    else:
        improvement = {
            "status": "not_run_insufficient_project_inputs",
            "repair_actions": [],
            "note": "No source, script, stage artifact, or final media was provided; model inference was not started.",
        }
    improvement_path = output_root / "autonomous_repair_and_learning_plan.json"
    _save_json(improvement_path, improvement)
    report["stages"]["self_improvement"] = {
        "status": improvement.get("status"),
        "action_count": len(improvement.get("repair_actions", [])),
        "output": str(improvement_path),
    }

    report["brain_usage"] = list(getattr(brain, "usage", []))
    report["publishable"] = not report["blockers"]
    report["status"] = "ready_for_publishing" if report["publishable"] else "autonomous_repair_required"
    report["autonomy_policy"] = (
        "No per-documentary human approval is requested. The controller researches, reviews, "
        "proposes revisions and runs QC automatically. It must not publish while material claims, "
        "asset rights or technical defects remain unresolved. Publishing itself requires a configured "
        "publisher adapter and credentials; this controller never invents or bypasses those."
    )
    _save_json(output_root / "orchestration_report.json", report)
    brain.close()
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    args = parser.parse_args()
    report = run_project(args.manifest, args.workspace)
    print(json.dumps({
        "project_id": report["project_id"],
        "status": report["status"],
        "publishable": report["publishable"],
        "blockers": report["blockers"],
        "output": str((args.workspace / report.get("stages", {}).get("source_verification", {}).get("output", "")).resolve()),
    }, indent=2))
    return 0 if report["publishable"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
