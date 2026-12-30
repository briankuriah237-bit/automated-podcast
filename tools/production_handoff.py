#!/usr/bin/env python3
"""Build a checksummed Runpod-ready production handoff from a verified project dossier.

This does not create a Pod or render media. It packages approved/candidate plans,
source provenance, evidence, rights requirements and measurable render settings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from tools.documentary_output_qc import inspect_rights_ledger

REQUIRED = {
    "source_register.json": "source_register",
    "source_verification.json": "source_verification",
    "story_outline_candidate.json": "story_outline",
    "script_draft_candidate.md": "script",
    "visual_plan_candidate.json": "visual_plan",
    "audio_plan_candidate.json": "audio_plan",
}
OPTIONAL = {
    "extracted_claims.json",
    "final_output_qc.json",
    "orchestration_report.json",
    "verified_evidence_register.json",
    "asset_rights_register_template.csv",
    "autonomous_repair_and_learning_plan.json",
    "thumbnail_concept_candidate.json",
    "thumbnail.jpg",
    "thumbnail.generation.json",
    "visual_asset_discovery.json",
    "resource_library_index.json",
    "resource_library_assessment.json",
}

def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _collect_asset_requirements(visual_plan: dict) -> list[dict]:
    candidates = []
    seen = set()
    for scene in visual_plan.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("scene_id") or scene.get("narration_section") or "scene_unassigned")
        for query in scene.get("asset_search_queries", []):
            text = str(query or "").strip()
            if not text:
                continue
            key = (scene_id, text.casefold())
            if key in seen:
                continue
            seen.add(key)
            candidates.append({
                "scene_id": scene_id,
                "search_query": text[:400],
                "asset_status": "not_acquired",
                "rights_status": "unknown_requires_asset_level_review",
                "licence": None,
                "creator": None,
                "source_url": None,
                "attribution": None,
                "not_approved_for_render": True,
            })
    return candidates[:500]

def build_handoff(project_dir: Path, manifest_path: Path, output_path: Path) -> dict:
    project_dir = project_dir.resolve()
    manifest_path = manifest_path.resolve()
    if not manifest_path.is_file():
        raise FileNotFoundError("Project manifest is missing.")
    manifest = _read_json(manifest_path)
    source_register_path = project_dir / "source_register.json"
    verification_path = project_dir / "source_verification.json"
    outline_path = project_dir / "story_outline_candidate.json"
    script_path = project_dir / "script_draft_candidate.md"
    visual_path = project_dir / "visual_plan_candidate.json"
    audio_path = project_dir / "audio_plan_candidate.json"

    paths = {
        "source_register": source_register_path,
        "source_verification": verification_path,
        "story_outline": outline_path,
        "script": script_path,
        "visual_plan": visual_path,
        "audio_plan": audio_path,
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        return {
            "status": "blocked_missing_required_artifacts",
            "missing_artifacts": missing,
            "handoff_path": None,
        }

    verification_envelope = _read_json(verification_path)
    verification = verification_envelope.get("verification", verification_envelope)
    source_register = _read_json(source_register_path)
    outline = _read_json(outline_path)
    visual_plan = _read_json(visual_path)
    audio_plan = _read_json(audio_path)
    report = _read_json(project_dir / "orchestration_report.json")
    asset_requirements = _collect_asset_requirements(visual_plan)
    claim_reviews = verification.get("claim_reviews", [])
    blocked_claims = [
        item for item in claim_reviews
        if not isinstance(item, dict) or item.get("verdict") != "supported"
    ]
    factual_status = verification.get("status", "not_supplied")
    if factual_status != "reviewed_with_support" or blocked_claims:
        factual_gate = "blocked"
    else:
        factual_gate = "passed_ai_assessment_requires_editorial_legal_review"

    required_asset_count = len(asset_requirements)
    rights_ledger_path = project_dir / "asset_rights_register_template.csv"
    rights_ledger_validation = inspect_rights_ledger(rights_ledger_path if rights_ledger_path.is_file() else None)
    rights_gate = "cleared" if rights_ledger_validation.get("status") == "cleared" else (
        "blocked_unacquired_assets" if required_asset_count else "blocked_unverified_visual_plan"
    )
    job = {
        "schema_version": "1.0",
        "project_id": manifest.get("project_id") or project_dir.name,
        "title": manifest.get("title") or manifest.get("topic"),
        "audience": manifest.get("audience", "United States"),
        "target_runtime_minutes": float(manifest.get("target_runtime_minutes", 25)),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "render_specification": {
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "resolution": "1920x1080",
            "aspect_ratio": "16:9",
            "frame_rate": "30",
            "audio_integrated_loudness_target_lufs": -16.0,
            "audio_true_peak_max_dbtp": -1.5,
            "subtitle_format": "srt",
            "chapters_required": True,
            "target_runtime_min_minutes": 20,
            "target_runtime_max_minutes": 30,
            "preferred_runtime_min_minutes": 24,
            "preferred_runtime_max_minutes": 26,
        },
        "source_evidence_gate": {
            "status": factual_gate,
            "verification_status": factual_status,
            "claim_count": verification.get("claim_count", len(claim_reviews)),
            "supported_claim_count": verification.get("supported_claim_count", 0),
            "blocked_claim_count": verification.get("blocked_claim_count", len(blocked_claims)),
            "publisher_corroboration_limit": "Distinct hostnames do not prove independent ownership or editorial independence.",
        },
        "asset_rights_gate": {
            "status": rights_gate,
            "asset_search_requirement_count": required_asset_count,
            "rights_ledger_validation": rights_ledger_validation,
            "required_fields_per_acquired_asset": [
                "source_url", "creator_or_rights_holder", "licence_or_legal_basis",
                "permission_scope", "attribution", "acquisition_timestamp", "scene_id",
            ],
            "unapproved_assets_must_not_be_rendered": True,
        },
        "production_sequence": [
            "validate_source_and_claim_register",
            "acquire_rights_cleared_visual_assets",
            "create_or_validate_narration_audio",
            "generate_scene_timeline_and_graphics",
            "assemble_edit_and_transitions",
            "mix_dialogue_music_and_effects",
            "render_h264_mp4_and_srt",
            "run_full_ffmpeg_and_subtitle_qc",
            "reconcile_render_defects_and_rerender",
            "produce_checksums_and_final_delivery_manifest",
        ],
        "production_gates": {
            "source_verification": factual_gate,
            "asset_rights": rights_gate,
            "final_video_qc": "not_run_no_final_video",
            "publishable": False,
            "reason": "Runpod handoff is a production work package, not approval to render or publish.",
        },
        "asset_requirements": asset_requirements,
        "outputs": {
            "outline": "story_outline_candidate.json",
            "script": "script_draft_candidate.md",
            "visual_plan": "visual_plan_candidate.json",
            "audio_plan": "audio_plan_candidate.json",
            "source_register": "source_register.json",
            "source_verification": "source_verification.json",
        },
        "runpod_resource_policy": {
            "create_resource": False,
            "resource_created": False,
            "requires_funded_account_and_separately_configured_production_adapter": True,
            "shutdown_after_job": True,
            "automatic_budget_enforcement_required": True,
        },
        "upstream_orchestration_status": report.get("status"),
        "upstream_blockers": report.get("blockers", []),
    }

    stage_dir = output_path.parent / "production_handoff"
    stage_dir.mkdir(parents=True, exist_ok=True)
    (stage_dir / "asset_requirements.json").write_text(
        json.dumps(asset_requirements, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for name, source_path in paths.items():
        destination = stage_dir / source_path.name
        destination.write_bytes(source_path.read_bytes())
    for name in OPTIONAL:
        source_path = project_dir / name
        if source_path.is_file():
            (stage_dir / name).write_bytes(source_path.read_bytes())
    (stage_dir / "production_job.json").write_text(
        json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    checksums = {}
    for file_path in sorted(stage_dir.iterdir()):
        if file_path.is_file():
            checksums[file_path.name] = _sha256(file_path)
    (stage_dir / "SHA256SUMS.json").write_text(
        json.dumps(checksums, indent=2, sort_keys=True), encoding="utf-8"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file_path in sorted(stage_dir.iterdir()):
            if not file_path.is_file():
                continue
            relative = PurePosixPath(file_path.name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe file path in production handoff.")
            archive.write(file_path, arcname=relative.as_posix())
    with zipfile.ZipFile(temp_path) as archive:
        bad = archive.testzip()
        if bad:
            temp_path.unlink(missing_ok=True)
            raise RuntimeError(f"Production handoff ZIP integrity failed: {bad}")
    temp_path.replace(output_path)

    return {
        "status": "handoff_created_with_gates_pending",
        "handoff_path": str(output_path),
        "handoff_sha256": _sha256(output_path),
        "required_asset_count": required_asset_count,
        "factual_gate": factual_gate,
        "rights_gate": rights_gate,
        "resource_created": False,
        "note": "This bundle does not establish licence clearance or permit rendering of unapproved assets.",
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("production_handoff.zip"))
    args = parser.parse_args()
    result = build_handoff(args.project_dir, args.manifest, args.output)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] != "blocked_missing_required_artifacts" else 2

if __name__ == "__main__":
    raise SystemExit(main())
