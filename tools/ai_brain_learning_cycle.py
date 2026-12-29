#!/usr/bin/env python3
"""Daily OpenAI intelligence cycle for the US documentary studio.

GPT-6.2 Sol performs structured systems strategy and creative direction. A
separate critic pass challenges assumptions and priorities. GPT-6.3 Astra can
be explicitly approved for engineering-grade reviews. Responses are cached
and cost-bounded; this learning cycle does not directly apply code patches.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.openai_studio_brain import OpenAIStudioBrain

VALID_STAGES = {
    "01_research", "02_story_development", "03_scriptwriting", "04_visual_research",
    "05_thumbnail_title", "06_narration", "07_editing", "08_audio",
    "09_quality_control", "10_youtube_publishing", "11_analytics_learning",
    "12_reliability_security",
}

def _load(path: Path, default):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default

def _trim_resource(item: dict) -> dict:
    return {
        "title": str(item.get("title") or "")[:180],
        "url": item.get("url"),
        "area": item.get("area"),
        "score": item.get("score"),
        "source_type_hint": item.get("source_type"),
        "published": item.get("published"),
        "verification_status": item.get("verification_status", "unverified_lead"),
        "search_backend": item.get("search_backend"),
    }

def build_brain_context(reports_dir: Path) -> dict:
    resources = _load(reports_dir / "public_resources.json", {})
    videos = _load(reports_dir / "competitor_videos.json", {})
    audit = _load(reports_dir / "studio_package_audit.json", {})
    backlog = _load(reports_dir / "improvement_backlog.json", [])
    techniques = _load(reports_dir / "technique_candidates.json", [])

    return {
        "research_run": {
            "status": resources.get("status"),
            "resource_count": resources.get("resource_count", 0),
            "coverage_areas": resources.get("areas_with_results", []),
            "coverage_area_count": resources.get("coverage_area_count", 0),
            "coverage_percent": resources.get("coverage_percent", 0),
            "provider_errors": resources.get("errors", [])[:8],
            "top_resource_leads": [_trim_resource(x) for x in resources.get("resources", [])[:18]],
        },
        "competitor_sample": {
            "status": videos.get("status"),
            "video_count": videos.get("video_count", 0),
            "query_outcomes": videos.get("query_outcomes", [])[:8],
            "sample": [{
                "video_id": x.get("video_id"),
                "title": str(x.get("title") or "")[:160],
                "channel": str(x.get("channel") or "")[:100],
                "url": x.get("url"),
                "published_at": x.get("published_at"),
                "duration_seconds": x.get("duration_seconds"),
                "views": x.get("views"),
                "views_per_hour_observed": x.get("views_per_hour_observed"),
            } for x in videos.get("videos", [])[:12]],
            "limitations": videos.get("limitations", [])[:8],
        },
        "package_audit": {
            "status": audit.get("status"),
            "health_score": audit.get("health_score"),
            "file_count": audit.get("file_count"),
            "python_file_count": audit.get("python_file_count"),
            "test_file_count": audit.get("test_file_count"),
            "stage_coverage": audit.get("stage_coverage", {}),
            "stage_capability_coverage_percent": audit.get("stage_capability_coverage_percent"),
            "python_static_scan": audit.get("python_static_scan"),
            "findings": audit.get("findings", [])[:15],
        },
        "current_improvement_backlog": backlog[:10] if isinstance(backlog, list) else [],
        "technique_candidates": [{
            "title": str(x.get("title") or "")[:160],
            "url": x.get("url"),
            "area": x.get("area"),
            "candidate_types": x.get("candidate_types", []),
            "discovery_score": x.get("discovery_score"),
            "evaluation_state": x.get("evaluation_state"),
            "licence_status": x.get("licence_status"),
            "adoption_approved": False,
        } for x in (techniques[:24] if isinstance(techniques, list) else [])],
        "stage_quality_standard": {
            "must_clear": [
                "source provenance and claim-to-source coverage",
                "originality, demand evidence and differentiation",
                "script chronology, fact linkage and narrative structure",
                "asset rights and visual accuracy",
                "thumbnail/title promise accuracy and mobile readability",
                "narration intelligibility and subtitle alignment",
                "editing continuity, pacing and visual relevance",
                "dialogue mix, loudness and true-peak compliance",
                "technical QC and full regression suite",
                "compute budget and verified shutdown",
                "YouTube metadata, caption and upload correctness",
                "analytics learning, backup and restore verification",
            ],
            "target_runtime_minutes": 25,
            "target_audience": "United States",
        },
    }

def _call(brain, role: str, task: str, context: dict, *, max_tokens: int, temperature: float) -> dict:
    result = brain.call_json(
        role, task, context, purpose="research",
        max_output_tokens=max_tokens, temperature=temperature,
    )
    return {
        "role": role,
        "status": result.status,
        "enabled": result.enabled,
        "data": result.data if isinstance(result.data, dict) else None,
        "error": result.error,
        "usage": result.usage,
    }

def _normalise_result(result: dict, allowed_urls: set[str]) -> dict:
    data = result.get("data") or {}
    valid_priorities = {"P0", "P1", "P2", "P3"}
    stages = []
    for item in data.get("stage_assessments", []):
        if not isinstance(item, dict) or item.get("stage") not in VALID_STAGES:
            continue
        priority = str(item.get("priority", "P2")).upper()
        stages.append({
            "stage": item["stage"],
            "priority": priority if priority in valid_priorities else "P2",
            "strengths": [str(x)[:250] for x in item.get("strengths", [])[:3]],
            "gaps": [str(x)[:300] for x in item.get("gaps", [])[:5]],
            "measurable_target": str(item.get("measurable_target") or "")[:400],
            "benchmark_or_test": str(item.get("benchmark_or_test") or "")[:500],
        })
    candidates = []
    for item in data.get("candidate_evaluations", []):
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        if url not in allowed_urls:
            continue
        candidates.append({
            "url": url,
            "area": item.get("area"),
            "decision": str(item.get("decision") or "evaluate"),
            "reason": str(item.get("reason") or "")[:500],
            "required_benchmark": str(item.get("required_benchmark") or "")[:500],
            "rights_and_security_checks": [str(x)[:250] for x in item.get("rights_and_security_checks", [])[:6]],
            "adoption_approved": False,
        })
    return {
        "stage_assessments": stages,
        "candidate_evaluations": candidates,
        "priority_findings": [str(x)[:500] for x in data.get("priority_findings", [])[:12]],
        "experiment_hypotheses": data.get("experiment_hypotheses", [])[:10],
        "roadmap": data.get("roadmap", [])[:10],
        "unresolved_questions": [str(x)[:400] for x in data.get("unresolved_questions", [])[:12]],
    }

def run_brain_cycle(reports_dir: Path, output_path: Path, brain=None) -> dict:
    reports_dir = reports_dir.resolve()
    output_path = output_path.resolve()
    context = build_brain_context(reports_dir)
    resources = _load(reports_dir / "public_resources.json", {})
    techniques = _load(reports_dir / "technique_candidates.json", [])
    allowed_urls = {x.get("url") for x in techniques if isinstance(x, dict) and x.get("url")}
    own_brain = brain is None
    brain = brain or OpenAIStudioBrain()
    calls: dict[str, dict] = {}
    started = datetime.now(timezone.utc)
    try:
        # OpenAI GPT-6.2 Sol: structured strategy and candidate triage.
        calls["openai_strategist"] = _call(
            brain, "brain_cycle_analyst",
            "Act as the lead research and systems architect. Inspect the supplied live audit and evidence. "
            "Return JSON keys: executive_assessment, stage_assessments (array of objects with stage, priority, "
            "strengths, gaps, measurable_target, benchmark_or_test), candidate_evaluations (array with url, area, "
            "decision, reason, required_benchmark, rights_and_security_checks), priority_findings (array), "
            "experiment_hypotheses (array with hypothesis, baseline_metric, target_metric, experiment, success_rule, "
            "rollback), roadmap (array), unresolved_questions (array). Assess all 12 production stages. Use only "
            "candidate URLs supplied in the context. Search scores are not evidence truth scores. Do not claim a "
            "feature works because a file or folder exists. No tool or model adoption without licence, security, "
            "compatibility, cost and benchmark checks. Never write or apply code.",
            context, max_tokens=1700, temperature=0.1,
        )

        # OpenAI GPT-6.2 Sol: independent creative and production-quality direction.
        creative_context = {
            "studio_evidence": context,
            "systems_architect_review": calls["openai_strategist"]["data"],
            "required_stage_ids": sorted(VALID_STAGES),
        }
        calls["openai_creative_director"] = _call(
            brain, "brain_cycle_creative",
            "Act as an elite documentary showrunner, creative director and post-production supervisor. "
            "Independently assess the whole production system. Return JSON keys: creative_assessment, "
            "stage_assessments (array with stage, priority, story_or_craft_risks, top_tier_standard, measurable_qc), "
            "story_and_retention_recommendations (array), visual_direction_recommendations (array), "
            "editing_and_sound_recommendations (array), packaging_recommendations (array), "
            "audience_learning_recommendations (array), unsupported_assumptions (array). Assess all 12 stages, "
            "not just writing and thumbnails. Do not copy competitors or invent performance data. Be specific, "
            "production-ready and measurable; distinguish observable defects from missing measurements.",
            creative_context, max_tokens=1900, temperature=0.2,
        )

        # OpenAI critic role: independent skeptical audit of the first two model outputs.
        critic_context = {
            "studio_evidence": context,
            "openai_strategist_strategy": calls["openai_strategist"]["data"],
            "openai_creative_director_creative_review": calls["openai_creative_director"]["data"],
        }
        calls["openai_critic"] = _call(
            brain, "brain_cycle_critic",
            "Act as the independent skeptical reviewer. Challenge both prior reviews. Identify unsupported "
            "assumptions, incorrect reading of metrics, source-quality problems, contradictory advice, hidden "
            "implementation costs, rights/security risks and any proposal that cannot be tested. Return JSON keys: "
            "review_status (accepted, accepted_with_changes, reject), critical_corrections (array), "
            "model_disagreements (array with topic, openai_strategist_position, openai_creative_director_position, your_resolution), "
            "final_priority_findings (array), final_experiments (array with hypothesis, baseline_metric, "
            "target_metric, test_method, success_rule, rollback), stage_risk_register (array), "
            "final_roadmap (array), reasons_to_hold (array). Do not approve unsupported claims or automatic "
            "adoption of discovered assets/tools. Do not suggest bypassing evidence, rights, budgets or tests.",
            critic_context, max_tokens=1700, temperature=0.6,
        )

        required = ("openai_strategist", "openai_creative_director", "openai_critic")
        all_ok = all(calls[key].get("status") == "completed" and calls[key].get("data") for key in required)
        safe_openai_strategist = _normalise_result(calls["openai_strategist"], allowed_urls)
        safe_openai_creative_director = _normalise_result(calls["openai_creative_director"], allowed_urls)
        output = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "engine": "OpenAI multi-role documentary intelligence",
            "status": "completed" if all_ok else "partial_or_degraded",
            "publishable_code_changes": False,
            "all_models_completed": all_ok,
            "models": {
                "openai_strategist": calls["openai_strategist"],
                "openai_creative_director": calls["openai_creative_director"],
                "openai_critic": calls["openai_critic"],
            },
            "normalised_strategy": safe_openai_strategist,
            "normalised_creative_review": safe_openai_creative_director,
            "final_independent_review": calls["openai_critic"]["data"],
            "candidate_url_allowlist_size": len(allowed_urls),
            "candidate_urls_outside_allowlist_discarded": (
                len(calls["openai_strategist"].get("data", {}).get("candidate_evaluations", []))
                - len(safe_openai_strategist["candidate_evaluations"])
            ) if calls["openai_strategist"].get("data") else 0,
            "runtime": {
                "elapsed_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 2),
                "api_cost_estimate_usd": round(getattr(brain, "spent_usd", 0.0), 6),
                "provider": "OpenAI Responses API",
                "mode": "OpenAI reasoning models; no local GGUF or Docker inference",
                "research_resource_count": resources.get("resource_count", 0),
            },
            "limitations": [
                "The OpenAI models analyze the supplied discovery/audit report; sources still require the separate claim-level verification workflow.",
                "Model-generated candidate rankings and improvement plans are proposals, not verified findings.",
                "No discovered dependency, model, dataset, footage, music or asset is installed or adopted automatically.",
                "No code patch is applied by this learning cycle. Guarded code self-improvement is a separate workflow with tests and rollback.",
                "OpenAI API inference is billed separately from ChatGPT; model usage is limited by per-request and per-run budgets and cached successful responses.",
                "Competitor-video learning currently uses public metadata (titles, channel, publish date, duration, views and observed changes), not full video/audio/transcripts or private YouTube Analytics such as impressions, CTR and audience retention.",
            ],
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
        return output
    finally:
        if own_brain:
            brain.close()

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, default=Path("reports/continuous-improvement"))
    parser.add_argument("--output", type=Path, default=Path("reports/ai-brain/daily_brain_report.json"))
    args = parser.parse_args()
    result = run_brain_cycle(args.reports_dir, args.output)
    print(json.dumps({
        "status": result["status"],
        "all_models_completed": result["all_models_completed"],
        "runtime": result["runtime"],
        "models": {
            key: {"status": value["status"], "error": value["error"], "usage": value["usage"]}
            for key, value in result["models"].items()
        },
        "output": str(args.output),
    }, indent=2))
    return 0 if result["all_models_completed"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
