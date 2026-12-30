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
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from tools.openai_studio_brain import OpenAIStudioBrain
from tools.source_verification import fetch_source, verify_claims_with_brain
from tools.documentary_output_qc import run_documentary_qc
from tools.production_handoff import build_handoff

STAGE_ROLES = {
    "story_outline": ("story_editor", "Evaluate the story architecture and return JSON keys: decision, strengths, weaknesses, structural_gaps, recommended_changes, factual_risks, originality_risks, acceptance_tests."),
    "script": ("script_editor", "Review the script and return JSON keys: decision, revised_script, material_claims, change_log, unsupported_or_unclear_claims, retention_risks, acceptance_tests. Do not add facts or quotations. Preserve citations and caveats."),
    "visual_plan": ("visual_director", "Review the visual plan and return JSON keys: decision, revised_visual_plan, scenes (array), asset_search_queries, rights_requirements, continuity_risks, acceptance_tests. Every proposed new asset must have rights_status='not_verified' until independently documented."),
    "audio_plan": ("sound_editor", "Review the audio plan and return JSON keys: decision, revised_audio_plan, mix_targets, narration_risks, sound_design_notes, acceptance_tests."),
}

def create_project_research_plan(manifest: dict, brain: OpenAIStudioBrain,
                                 resource_library: dict | None = None) -> dict:
    title = str(manifest.get("title") or "").strip()
    topic = str(manifest.get("topic") or title).strip()
    if not topic:
        return {"status": "blocked_missing_topic", "research_queries": [], "error": "Project manifest has no title or topic."}
    result = brain.call_json(
        "research_director",
        "Plan a rigorous US investigative documentary research sprint. Return JSON keys: "
        "central_question, candidate_angles (array), research_questions (array), "
        "primary_record_targets (array), research_queries (array of short search strings), "
        "counter_evidence_queries (array), resource_research_queries (array of short search strings), "
        "resource_assessment (object containing useful_resources [{resource_id,relevance_score,value_category,use_category}], "
        "ignored_resources [{resource_id,reason_code}], coverage_gaps [strings], independent_research_required boolean), "
        "Use only these value_category codes: documentary_evidence_lead, visual_reference, chronology, background_context, corroboration_lead, other. "
        "Use only these use_category codes: develop_research_questions, visual_planning, story_context, fact_check_lead, exclude. "
        "Use only these reason_code values: unrelated, duplicate, low_evidence_value, low_visual_value, unreadable, rights_or_provenance_unclear, outside_scope, other. "
        "Never quote, reproduce or return private upload text or personal data in the assessment; only return IDs, numeric relevance and category codes. "
        "unresolved_unknowns (array), timeline_targets (array). "
        "Before planning web searches, assess each Cloudflare R2 resource supplied in context. "
        "Use only items with clear subject relevance and distinct evidence or visual value; identify duplicates, weak, irrelevant or inaccessible items and explain why they add no value. "
        "A user-uploaded item is an unverified lead, not a verified fact or a rights-cleared asset. Do not cite it as independently verified. Do not quote or reproduce private upload text in the assessment; return only resource IDs, a relevance score, and short category codes. "
        "Generate resource_research_queries for material gaps, then ALWAYS perform independent online research for primary records, corroboration and counter-evidence, even if the library appears comprehensive. "
        "Do not make web research conditional on the library being empty. Generate 6-10 distinct, high-yield queries. Prefer court records, regulators, SEC filings, "
        "government archives, congressional records, company filings and original interviews. "
        "Also search for independent reporting and credible counter-evidence. Never assume allegations are true.",
        {
            "title": title,
            "topic": topic,
            "audience": manifest.get("audience", "United States"),
            "angle_hint": manifest.get("angle_hint"),
            "time_period": manifest.get("time_period"),
            "known_people_or_entities": manifest.get("known_people_or_entities", [])[:20],
            "seed_urls": manifest.get("source_urls", [])[:12],
            "creative_brief": manifest.get("creative_brief"),
            "competitor_reference_urls": manifest.get("competitor_reference_urls", [])[:8],
            "competitor_profile": manifest.get("_competitor_profile", {}),
            "thumbnail_brief": manifest.get("thumbnail_brief"),
            "user_resource_library": (resource_library or {}).get("context", [])[:24],
            "resource_library_status": (resource_library or {}).get("status", "not_configured"),
            "resource_library_rule": "The R2 library is optional supplementary material. Assess relevance; if an item adds no value, exclude it and fill the gap using independent discovery.",
        },
        max_output_tokens=1800,
        temperature=0.15,
        image_data_urls=(resource_library or {}).get("image_data_urls", [])[:6],
    )
    if result.status != "completed" or not result.data:
        fallback = [
            f"{topic} official records court filings government documents",
            f"{topic} timeline primary sources archives",
            f"{topic} independent reporting counter evidence response",
            f"{topic} SEC filings annual reports regulatory documents",
            f"{topic} congressional hearing lawsuit investigation records",
            f"{topic} historical archive original documents",
        ]
        return {
            "status": "degraded_fallback_queries",
            "research_queries": fallback,
            "error": result.error or result.status,
            "usage": result.usage,
        }
    queries = []
    for key in ("research_queries", "counter_evidence_queries"):
        for item in result.data.get(key, []):
            query = str(item.get("query") if isinstance(item, dict) else item or "").strip()
            if query and len(query) <= 300 and query.casefold() not in {x.casefold() for x in queries}:
                queries.append(query)
            if len(queries) >= 10:
                break
        if len(queries) >= 10:
            break
    if not queries:
        queries = [f"{topic} official records court filings", f"{topic} independent reporting counter evidence"]
    return {
        **result.data,
        "status": "completed",
        "research_queries": queries,
        "usage": result.usage,
    }


def discover_project_sources(research_plan: dict, seed_urls: list[str], limit: int = 40,
                             cached_discovery: list[dict] | None = None,
                             research_engine=None) -> dict:
    """Always discover sources independently; supplied URLs are optional relevance-tested leads."""
    from tools.source_verification import validate_public_url
    from tools.openai_research_engine import OpenAIResearchEngine

    queries = [str(item).strip() for item in research_plan.get("research_queries", [])[:10] if str(item).strip()]
    resource_queries = research_plan.get("resource_research_queries", [])
    if not isinstance(resource_queries, list):
        resource_queries = []
    for item in resource_queries[:5]:
        query = str(item.get("query") if isinstance(item, dict) else item or "").strip()
        if query and query.casefold() not in {value.casefold() for value in queries}:
            queries.append(query)
        if len(queries) >= 10:
            break
    if not queries:
        topic = str(research_plan.get("topic") or "documentary topic")
        queries = [
            f"{topic} official court filings government records",
            f"{topic} independent reporting counter evidence",
        ]

    supplied_urls = []
    for raw_url in seed_urls or []:
        try:
            normalized = validate_public_url(str(raw_url))
        except Exception:
            continue
        if normalized and normalized not in supplied_urls:
            supplied_urls.append(normalized)
        if len(supplied_urls) >= 20:
            break

    cached_rows = []
    cached_seen = set()
    for item in cached_discovery or []:
        if not isinstance(item, dict):
            continue
        try:
            url = validate_public_url(str(item.get("url") or ""))
        except Exception:
            continue
        if not url or url in cached_seen:
            continue
        cached_seen.add(url)
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        cached_rows.append({
            "url": url,
            "title": str(item.get("title") or "")[:400],
            "snippet": str(item.get("snippet") or item.get("summary") or "")[:1400],
            "query": str(item.get("query") or "cached_topic_scout")[:300],
            "backend": "cached_topic_scout_supplement",
            "source_type_hint": item.get("source_type_hint") or (
                "primary_or_official_candidate" if host.endswith(".gov") or host.endswith(".edu")
                or host in {"sec.gov", "archives.gov", "loc.gov", "congress.gov"}
                else "independent_reporting_candidate"
            ),
            "verification_status": "unverified_lead",
            "published": item.get("published"),
            "source_origin": "cached_supplement",
        })

    # A cache or user-provided URL must never short-circuit independent topic research.
    engine = research_engine or OpenAIResearchEngine(max_calls=1)
    result = engine.research_sources(
        {"project_primary_and_independent_sources": queries},
        max_results=max(8, min(int(limit), 40)),
        depth="standard",
        search_context_size="low",
        reference_urls=supplied_urls,
    )

    online_rows = []
    seen = set()
    for item in result.get("resources", []):
        if not isinstance(item, dict):
            continue
        try:
            url = validate_public_url(str(item.get("url") or ""))
        except Exception:
            continue
        if not url or url in seen:
            continue
        seen.add(url)
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        primary_candidate = host.endswith(".gov") or host.endswith(".edu") or host in {
            "sec.gov", "archives.gov", "loc.gov", "congress.gov"
        }
        online_rows.append({
            "url": url,
            "title": str(item.get("title") or "")[:400],
            "snippet": str(item.get("summary") or item.get("why_relevant") or "")[:1400],
            "query": str(item.get("query") or "")[:300],
            "backend": "openai:" + str(result.get("model") or "unknown"),
            "source_type_hint": "primary_or_official_candidate" if primary_candidate else "independent_reporting_candidate",
            "verification_status": "unverified_lead",
            "source_origin": "independent_online_discovery",
        })

    relevant_reference_rows = []
    supplied_lookup = set(supplied_urls)
    for item in result.get("relevant_user_references", []):
        if not isinstance(item, dict):
            continue
        try:
            url = validate_public_url(str(item.get("url") or ""))
        except Exception:
            continue
        if not url or url not in supplied_lookup or url in seen:
            continue
        seen.add(url)
        relevant_reference_rows.append({
            "url": url,
            "title": "",
            "snippet": str(item.get("reason") or "")[:800],
            "query": "operator-supplied reference relevance assessment",
            "backend": "openai_relevance_assessment",
            "source_type_hint": "optional_user_reference",
            "verification_status": "unverified_lead",
            "source_origin": "operator_supplied_relevant_lead",
            "relevance_score": item.get("relevance_score"),
        })

    rows = online_rows + cached_rows + relevant_reference_rows
    urls = []
    for item in rows:
        if item["url"] not in urls:
            urls.append(item["url"])
        if len(urls) >= limit:
            break

    raw_status = result.get("status", "blocked_openai_research")
    status = "ok" if raw_status == "completed" and online_rows else (
        "degraded" if rows else raw_status
    )
    return {
        "status": status,
        "provider": "openai",
        "model": result.get("model"),
        "independent_research_performed": raw_status == "completed",
        "queries_run": len(queries),
        "search_result_count": len(online_rows),
        "cached_supplement_count": len(cached_rows),
        "user_supplied_candidate_count": len(supplied_urls),
        "relevant_user_reference_count": len(relevant_reference_rows),
        "source_urls_selected": len(urls),
        "urls": urls[:limit],
        "results": rows[:limit],
        "errors": [] if raw_status == "completed" else [result.get("reason") or result.get("error") or raw_status],
        "query_outcomes": [{
            "query": query,
            "status": "searched" if raw_status == "completed" else raw_status,
            "provider": "openai_responses_web_search",
            "result_count": len(online_rows),
        } for query in queries],
        "search_call_count": result.get("search_call_count", 0),
        "estimated_cost_usd": result.get("estimated_cost_usd", 0.0),
        "usage": result.get("usage", {}),
        "coverage_gaps": result.get("coverage_gaps", []),
        "important_disagreements": result.get("important_disagreements", []),
    }


def discover_visual_asset_sources(title: str, visual_plan: dict, reference_urls: list[str],
                                  research_engine) -> dict:
    """Find image/footage archive and collection pages; never infer asset rights from search."""
    from tools.source_verification import validate_public_url

    queries = []
    for raw in visual_plan.get("asset_search_queries", []) if isinstance(visual_plan, dict) else []:
        query = str(raw.get("query") if isinstance(raw, dict) else raw or "").strip()
        if query and query.casefold() not in {item.casefold() for item in queries}:
            queries.append(query)

    scenes = visual_plan.get("scenes", []) if isinstance(visual_plan, dict) else []
    for scene in scenes if isinstance(scenes, list) else []:
        if not isinstance(scene, dict):
            continue
        for raw in scene.get("asset_search_queries", [])[:4]:
            query = str(raw.get("query") if isinstance(raw, dict) else raw or "").strip()
            if query and query.casefold() not in {item.casefold() for item in queries}:
                queries.append(query)
            if len(queries) >= 3:
                break
        if len(queries) >= 3:
            break

    defaults = [
        f"{title} historical photographs official archive image collection rights",
        f"{title} archival film footage government or institutional collection",
        f"{title} original documents maps photographs public records image archive",
    ]
    for query in defaults:
        if len(queries) >= 5:
            break
        if query.casefold() not in {item.casefold() for item in queries}:
            queries.append(query)

    # Add a rights-aware phrase without assuming that public visibility means permission.
    queries = [
        (query if re.search(r"photo|image|footage|archive|licen[cs]e|public domain", query, re.I)
         else query + " archival photographs images footage rights licensing")
        for query in queries[:5]
    ]
    result = research_engine.research_sources(
        {"visual_image_and_footage_candidates": queries},
        max_results=16,
        depth="standard",
        search_context_size="low",
        reference_urls=reference_urls or [],
    )

    candidates = []
    for index, item in enumerate(result.get("resources", []), start=1):
        if not isinstance(item, dict):
            continue
        candidates.append({
            "candidate_id": f"visual_asset_{index:03d}",
            "title": str(item.get("title") or "")[:400],
            "source_page_url": item.get("url"),
            "description": str(item.get("summary") or item.get("why_relevant") or "")[:1200],
            "matched_query": str(item.get("query") or "")[:300],
            "asset_type": "image_or_footage_source_candidate",
            "rights_status": "not_verified_requires_item_level_review",
            "commercial_youtube_use": "not_established",
            "required_checks": [
                "identify the exact item and creator",
                "read the item-level licence and permitted commercial use",
                "confirm attribution and modification requirements",
                "retain a copy of the rights evidence before use",
            ],
        })

    allowed_visual_references = set()
    for raw_url in reference_urls or []:
        try:
            allowed_visual_references.add(validate_public_url(str(raw_url)))
        except Exception:
            continue
    relevant_user_assets = [{
        "source_page_url": item.get("url"),
        "relevance_score": item.get("relevance_score"),
        "reason": item.get("reason"),
        "rights_status": "not_verified_requires_item_level_review",
    } for item in result.get("relevant_user_references", [])
      if isinstance(item, dict) and item.get("url") in allowed_visual_references]

    return {
        "status": result.get("status", "blocked_openai_research"),
        "provider": "openai",
        "model": result.get("model"),
        "independent_online_discovery": True,
        "queries": queries,
        "candidate_count": len(candidates),
        "candidates": candidates,
        "relevant_user_supplied_visual_references": relevant_user_assets,
        "search_call_count": result.get("search_call_count", 0),
        "estimated_cost_usd": result.get("estimated_cost_usd", 0.0),
        "coverage_gaps": result.get("coverage_gaps", []),
        "important_disagreements": result.get("important_disagreements", []),
        "note": "These are online source-page leads, not downloaded, licensed or rights-cleared media.",
    }


def _source_context(sources: list[dict], limit: int = 8, excerpt_chars: int = 1000) -> list[dict]:
    ordered = sorted(
        sources,
        key=lambda item: (
            1 if item.get("source_type_hint") == "primary_or_official_candidate" else 0,
            len(str(item.get("text") or "")),
        ),
        reverse=True,
    )
    return [{
        "source_id": source.get("source_id"),
        "title": source.get("title"),
        "author": source.get("author"),
        "publisher_host": source.get("publisher_host"),
        "publication_date": source.get("publication_date"),
        "source_type_hint": source.get("source_type_hint"),
        "url": source.get("canonical_url"),
        "text_excerpt": str(source.get("text") or "")[:excerpt_chars],
    } for source in ordered[:limit]]


def draft_project_artifacts(manifest: dict, sources: list[dict], output_root: Path,
                            brain: OpenAIStudioBrain, existing_outline: str | None = None,
                            resource_context: list[dict] | None = None,
                            resource_image_data_urls: list[str] | None = None) -> dict:
    title = str(manifest.get("title") or manifest.get("topic") or "").strip()
    target_minutes = float(manifest.get("target_runtime_minutes", 25))
    target_words = int(target_minutes * float(manifest.get("narration_words_per_minute", 145)))
    source_context = _source_context(sources, 6, 500)
    if not title or not source_context:
        return {"status": "blocked_missing_title_or_sources", "generated_artifacts": []}

    outline_result = brain.call_json(
        "story_editor",
        "Create an original investigative documentary story blueprint. Return JSON keys: "
        "working_title, central_question, defensible_angle, thesis_hypothesis, audience_promise, "
        "chronology (array), sections (array of 6-9 objects with section_id, title, purpose, "
        "narrative_turn, target_words, source_ids, questions_to_resolve), counter_evidence_to_include, "
        "legal_and_fairness_risks, open_questions, ending_resolution. "
        "Use only supplied source IDs. Do not present a hypothesis as established fact. "
        "Plan for the requested word count and runtime. If an existing outline is supplied, assess and improve its structure rather than disregarding it; preserve good ideas but do not treat its factual claims as verified.",
        {
            "title": title,
            "topic": manifest.get("topic", title),
            "angle_hint": manifest.get("angle_hint"),
            "audience": manifest.get("audience", "United States"),
            "target_runtime_minutes": target_minutes,
            "target_script_words": target_words,
            "sources": source_context,
            "user_uploaded_resource_leads": resource_context or [],
            "resource_handling_rule": "Use only items marked relevant by the resource assessment. They are supplementary and unverified; do not cite them as verified source IDs or state factual claims based on them without independent corroboration.",
            "existing_outline": (existing_outline or "")[:5000],
            "creative_brief": manifest.get("creative_brief"),
            "competitor_reference_urls": manifest.get("competitor_reference_urls", [])[:8],
            "competitor_profile": manifest.get("_competitor_profile", {}),
            "thumbnail_brief": manifest.get("thumbnail_brief"),
            "visual_style_preferences": manifest.get("visual_style_preferences"),
        },
        max_output_tokens=1800,
        temperature=0.2,
        image_data_urls=(resource_image_data_urls or [])[:6],
    )
    if outline_result.status != "completed" or not outline_result.data:
        return {"status": "outline_failed", "error": outline_result.error, "generated_artifacts": []}
    known_source_ids = {str(source.get("source_id")) for source in sources if source.get("source_id")}
    sections = []
    for index, item in enumerate(outline_result.data.get("sections", [])[:9], start=1):
        if not isinstance(item, dict) or not str(item.get("title") or "").strip():
            continue
        valid_ids = [str(source_id) for source_id in item.get("source_ids", [])
                     if str(source_id) in known_source_ids]
        sections.append({
            "section_id": str(item.get("section_id") or f"section_{index}"),
            "title": str(item["title"])[:250],
            "purpose": str(item.get("purpose") or "")[:800],
            "narrative_turn": str(item.get("narrative_turn") or "")[:500],
            "target_words": max(250, min(650, int(item.get("target_words") or target_words // 8))),
            "source_ids": valid_ids,
            "questions_to_resolve": item.get("questions_to_resolve", [])[:8],
        })
    if len(sections) < 5:
        return {
            "status": "outline_incomplete",
            "error": "The model returned fewer than five usable documentary sections.",
            "sections_returned": len(sections),
            "generated_artifacts": [],
            "usage": outline_result.usage,
        }

    outline = {
        **outline_result.data,
        "sections": sections,
        "source_ids_available": sorted(known_source_ids),
        "target_runtime_minutes": target_minutes,
        "target_script_words": target_words,
        "status": "candidate_not_fact_cleared",
    }
    _save_json(output_root / "story_outline_candidate.json", outline)
    section_results = []
    script_parts = []
    for index, section in enumerate(sections, start=1):
        selected_sources = [source for source in sources if source.get("source_id") in section["source_ids"]]
        if len(selected_sources) < 2:
            # Add additional primary and independent sources so the writer is not
            # forced to invent connective facts where the outline omitted citations.
            for source in sources:
                if source not in selected_sources:
                    selected_sources.append(source)
                if len(selected_sources) >= 3:
                    break
        context_sources = _source_context(selected_sources, 3, 900)
        result = brain.call_json(
            "script_writer",
            "Write this one section of an original US investigative documentary. Return JSON keys: "
            "section_title, narration, source_refs (array of supplied source_id strings), "
            "visual_cues (array), unresolved_claims (array), caveats (array). "
            "Target the requested word count. Never invent direct quotations, conversations, scenes, "
            "private thoughts, dates, statistics, motives or source references. Attribute allegations; "
            "include counter-evidence; distinguish documented facts from inference. Use narration prose, "
            "not production notes, and cite source IDs after supported factual passages.",
            {
                "working_title": outline.get("working_title", title),
                "central_question": outline.get("central_question"),
                "defensible_angle": outline.get("defensible_angle"),
                "chronology": outline.get("chronology", [])[:10],
                "section": section,
                "section_number": index,
                "section_count": len(sections),
                "target_words": section["target_words"],
                "sources": context_sources,
                "user_uploaded_resource_leads": resource_context or [],
                "resource_handling_rule": "Treat uploaded files and their transcripts as unverified reference leads. They may suggest questions or context but are not source_ids and cannot replace primary evidence or independent corroboration.",
                "creative_brief": manifest.get("creative_brief"),
                "competitor_profile": manifest.get("_competitor_profile", {}),
                "visual_style_preferences": manifest.get("visual_style_preferences"),
            },
            max_output_tokens=1200,
            temperature=0.25,
        )
        if result.status != "completed" or not result.data:
            section_results.append({"section_id": section["section_id"], "status": result.status, "error": result.error})
            continue
        narration = str(result.data.get("narration") or "").strip()
        valid_refs = [str(value) for value in result.data.get("source_refs", [])
                      if str(value) in known_source_ids]
        word_count = len(re.findall(r"\b[\w’'-]+\b", narration))
        section_ok = word_count >= int(section["target_words"] * 0.45) and bool(valid_refs)
        section_results.append({
            "section_id": section["section_id"],
            "status": "completed" if section_ok else "incomplete",
            "word_count": word_count,
            "source_refs": valid_refs,
            "unresolved_claims": result.data.get("unresolved_claims", [])[:12],
            "caveats": result.data.get("caveats", [])[:12],
            "usage": result.usage,
        })
        if narration:
            script_parts.append(
                f"## {section['title']}\n\n{narration}\n\n"
                f"Source references: {', '.join(valid_refs)}\n"
            )
    script_text = "\n\n".join(script_parts).strip()
    script_words = len(re.findall(r"\b[\w’'-]+\b", script_text))
    successful_sections = sum(item["status"] == "completed" for item in section_results)
    script_status = "completed" if successful_sections == len(sections) and script_words >= int(target_words * 0.75) else "partial"
    (output_root / "script_draft_candidate.md").write_text(script_text, encoding="utf-8")
    visual_result = brain.call_json(
        "visual_director",
        "Create a documentary visual direction plan. Return JSON keys: scenes (array of scene_id, narration_section, purpose, visual_type, shot_description, on_screen_text, source_ids, asset_search_queries, graphics_notes), visual_style, map_and_data_graphics, continuity_rules, rights_review_required. Only reference supplied sources. Mark every new footage/image suggestion as rights_status not_verified. Do not pretend a suggested asset exists.",
        {
            "title": title,
            "runtime_minutes": target_minutes,
            "outline": outline,
            "script_sections": [{"title": section["title"], "purpose": section["purpose"], "source_ids": section["source_ids"]} for section in sections],
            "creative_brief": manifest.get("creative_brief"),
            "competitor_profile": manifest.get("_competitor_profile", {}),
            "visual_style_preferences": manifest.get("visual_style_preferences"),
            "source_register": [
                {key: source.get(key) for key in ("source_id", "title", "author", "publisher_host",
                                                    "publication_date", "source_type_hint", "url")}
                for source in source_context[:6]
            ],
            "user_uploaded_visual_resources": resource_context or [],
            "resource_rights_rule": "Uploaded visual files are not automatically licensed or cleared. Preserve their resource_id and require item-level rights review before use.",
        },
        max_output_tokens=1500,
        temperature=0.2,
        image_data_urls=(resource_image_data_urls or [])[:6],
    )
    audio_result = brain.call_json(
        "sound_editor",
        "Create a professional documentary narration and sound plan. Return JSON keys: narration_direction, pronunciation_watchlist, ambience_strategy, music_strategy, transition_design, mix_targets, loudness_target, true_peak_limit, dialogue_priority, quality_checks. Do not specify any unlicensed track or asset as approved.",
        {
            "title": title,
            "runtime_minutes": target_minutes,
            "tone": manifest.get("tone", "serious investigative journalism"),
            "creative_brief": manifest.get("creative_brief"),
            "competitor_profile": manifest.get("_competitor_profile", {}),
            "script_word_count": script_words,
            "outline": {"working_title": outline.get("working_title"), "sections": sections},
        },
        max_output_tokens=1000,
        temperature=0.15,
    )
    if visual_result.status == "completed" and visual_result.data:
        visual_data = visual_result.data
        visual_data["rights_status"] = "not_verified_requires_asset_level_clearance"
        _save_json(output_root / "visual_plan_candidate.json", visual_data)
    if audio_result.status == "completed" and audio_result.data:
        _save_json(output_root / "audio_plan_candidate.json", audio_result.data)
    thumbnail_result = brain.call_json(
        "thumbnail_director",
        "Create three original high-CTR documentary thumbnail concepts, each with a distinct composition. Return JSON keys: concepts (array of concept_id, concept_name, focal_subject, composition, background, colour_palette, typography, exact_short_text, emotional_question, supporting_visuals, contrast_strategy, mobile_legibility, title_pairing, generation_prompt, accuracy_and_rights_checks), recommended_concept_id, final_title_options, thumbnail_quality_checks. Use the supplied story, verified source context, creative brief and thumbnail brief. Study competitor references only for high-level category conventions; do not copy a recognisable layout, image, wording, colours as a signature, logo or other distinctive expression. Do not depict unverified events or imply evidence that is not in the story. Keep wording short and legible at mobile size.",
        {
            "title": title,
            "thumbnail_brief": manifest.get("thumbnail_brief"),
            "creative_brief": manifest.get("creative_brief"),
            "competitor_profile": manifest.get("_competitor_profile", {}),
            "visual_style_preferences": manifest.get("visual_style_preferences"),
            "outline": outline,
            "script_opening": script_text[:2200],
            "script_ending": script_text[-1200:],
            "source_register": source_context[:5],
            "user_uploaded_visual_resources": resource_context or [],
        },
        max_output_tokens=1800,
        temperature=0.2,
        image_data_urls=(resource_image_data_urls or [])[:6],
    )
    if thumbnail_result.status == "completed" and thumbnail_result.data:
        thumbnail_data = thumbnail_result.data
        thumbnail_data["status"] = "candidate_design_spec_not_rendered_image"
        _save_json(output_root / "thumbnail_concept_candidate.json", thumbnail_data)
    usage = [outline_result.usage, visual_result.usage, audio_result.usage, thumbnail_result.usage]
    usage.extend(item.get("usage") for item in section_results if item.get("usage"))
    return {
        "status": "completed" if script_status == "completed" and visual_result.status == "completed" and audio_result.status == "completed" and thumbnail_result.status == "completed" else "partial",
        "outline_status": "completed",
        "script_status": script_status,
        "script_word_count": script_words,
        "target_script_words": target_words,
        "sections_completed": successful_sections,
        "sections_total": len(sections),
        "section_results": section_results,
        "visual_plan_status": visual_result.status,
        "audio_plan_status": audio_result.status,
        "thumbnail_concept_status": thumbnail_result.status,
        "thumbnail_concept_path": str(output_root / "thumbnail_concept_candidate.json"),
        "outline_path": str(output_root / "story_outline_candidate.json"),
        "script_path": str(output_root / "script_draft_candidate.md"),
        "visual_plan_path": str(output_root / "visual_plan_candidate.json"),
        "audio_plan_path": str(output_root / "audio_plan_candidate.json"),
        "usage": [item for item in usage if item],
        "note": "All generated script and production plans remain candidates until source verification, rights clearance and final-output QC pass.",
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

def _copy_handoff_artifact(source: Path | None, destination: Path, *, structured_json: bool = False) -> Path | None:
    if not source or not source.is_file():
        return None
    source = source.resolve()
    destination = destination.resolve()
    if source == destination:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    raw = source.read_text(encoding="utf-8", errors="replace")
    if structured_json:
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                parsed = {"raw_artifact": parsed, "status": "candidate_unparsed"}
        except json.JSONDecodeError:
            parsed = {
                "raw_artifact_text": raw,
                "status": "candidate_unparsed",
                "note": "Existing plan was copied but is not structured JSON; downstream production must parse and review it.",
            }
        destination.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        destination.write_text(raw, encoding="utf-8")
    return destination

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
            boundary = max(value.rfind("\n", start + int(max_chars * 0.6), end),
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


def extract_claims_from_script(script: str, brain: OpenAIStudioBrain) -> dict:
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
            normalized = re.sub(r"\W+", " ", claim_text.casefold()).strip()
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


def _stage_review(stage: str, text: str, context: dict, brain: OpenAIStudioBrain, purpose: str) -> dict:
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

def create_improvement_plan(results: dict, brain: OpenAIStudioBrain) -> dict:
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

def generate_missing_production_plans(
    script_text: str,
    manifest: dict,
    sources: list[dict],
    output_root: Path,
    brain: OpenAIStudioBrain,
    *,
    need_outline: bool,
    need_visual_plan: bool,
    need_audio_plan: bool,
) -> dict:
    """Generate missing editorial/visual/audio plans from an existing script, in context-safe sections."""
    if not script_text.strip():
        return {"status": "blocked_missing_script", "generated": []}
    chunks = _split_text(script_text, max_chars=3400, overlap=120)
    source_context = _source_context(sources, 3, 450)
    known_source_ids = {str(source.get("source_id")) for source in sources if source.get("source_id")}
    usage = []
    outline_sections = []
    visual_scenes = []
    section_failures = []
    for index, chunk in enumerate(chunks, start=1):
        if need_outline:
            outline_result = brain.call_json(
                "story_editor",
                "Extract the documentary structure from this supplied script section. Return JSON keys: "
                "sections (array of section_id, title, purpose, narrative_turn, source_ids), "
                "chronology_points, unresolved_questions, narrative_weaknesses. Do not invent facts or new scenes.",
                {"script_section": chunk, "section_number": index, "section_count": len(chunks),
                 "title": manifest.get("title"), "source_register": source_context},
                max_output_tokens=850, temperature=0.1,
            )
            if outline_result.usage:
                usage.append(outline_result.usage)
            if outline_result.status == "completed" and outline_result.data:
                for row in outline_result.data.get("sections", [])[:8]:
                    if isinstance(row, dict) and row.get("title"):
                        outline_sections.append({
                            **row,
                            "source_ids": [str(x) for x in row.get("source_ids", []) if str(x) in known_source_ids],
                        })
            else:
                section_failures.append({"section": index, "stage": "outline", "status": outline_result.status,
                                         "error": outline_result.error})
        if need_visual_plan:
            visual_result = brain.call_json(
                "visual_director",
                "Create an evidence-led visual shot plan for this script section. Return JSON keys: "
                "scenes (array of narration_section, purpose, visual_type, shot_description, on_screen_text, "
                "source_ids, asset_search_queries, graphics_notes), continuity_rules. "
                "Every new footage/image suggestion must be labelled rights_status='not_verified'. "
                "Do not invent assets, licences, archive IDs, or claim a visual exists.",
                {"script_section": chunk, "section_number": index, "section_count": len(chunks),
                 "title": manifest.get("title"), "source_register": source_context},
                max_output_tokens=900, temperature=0.15,
            )
            if visual_result.usage:
                usage.append(visual_result.usage)
            if visual_result.status == "completed" and visual_result.data:
                for scene in visual_result.data.get("scenes", [])[:20]:
                    if isinstance(scene, dict):
                        scene["source_ids"] = [str(x) for x in scene.get("source_ids", []) if str(x) in known_source_ids]
                        scene["rights_status"] = "not_verified_requires_asset_level_clearance"
                        visual_scenes.append(scene)
            else:
                section_failures.append({"section": index, "stage": "visual_plan", "status": visual_result.status,
                                         "error": visual_result.error})

    generated = []
    if need_outline:
        if outline_sections:
            outline_data = {
                "title": manifest.get("title"),
                "sections": outline_sections,
                "status": "candidate_requires_editorial_review",
                "source_ids_available": sorted(known_source_ids),
            }
            _save_json(output_root / "story_outline_candidate.json", outline_data)
            generated.append("story_outline")
        else:
            section_failures.append({"stage": "outline", "status": "empty_output"})
    if need_visual_plan:
        if visual_scenes:
            visual_data = {
                "title": manifest.get("title"),
                "scenes": visual_scenes,
                "rights_status": "not_verified_requires_asset_level_clearance",
                "status": "candidate_requires_visual_and_rights_review",
            }
            _save_json(output_root / "visual_plan_candidate.json", visual_data)
            generated.append("visual_plan")
        else:
            section_failures.append({"stage": "visual_plan", "status": "empty_output"})

    if need_audio_plan:
        audio_result = brain.call_json(
            "sound_editor",
            "Create a professional documentary narration and sound plan for the supplied script. Return JSON keys: "
            "narration_direction, pronunciation_watchlist, ambience_strategy, music_strategy, transition_design, "
            "mix_targets, loudness_target, true_peak_limit, dialogue_priority, quality_checks. "
            "Do not claim any music or sound asset is licensed.",
            {
                "title": manifest.get("title"),
                "target_runtime_minutes": manifest.get("target_runtime_minutes", 25),
                "tone": manifest.get("tone", "serious investigative journalism"),
                "script_word_count": len(re.findall(r"\b[\w’'-]+\b", script_text)),
                "script_opening": script_text[:2500],
                "script_ending": script_text[-1800:],
            },
            max_output_tokens=1000, temperature=0.1,
        )
        if audio_result.usage:
            usage.append(audio_result.usage)
        if audio_result.status == "completed" and audio_result.data:
            _save_json(output_root / "audio_plan_candidate.json", audio_result.data)
            generated.append("audio_plan")
        else:
            section_failures.append({"stage": "audio_plan", "status": audio_result.status,
                                     "error": audio_result.error})

    required = sum([need_outline, need_visual_plan, need_audio_plan])
    status = "completed" if len(generated) == required and not section_failures else "partial"
    return {
        "status": status,
        "generated": generated,
        "outline_path": str(output_root / "story_outline_candidate.json") if "story_outline" in generated else None,
        "visual_plan_path": str(output_root / "visual_plan_candidate.json") if "visual_plan" in generated else None,
        "audio_plan_path": str(output_root / "audio_plan_candidate.json") if "audio_plan" in generated else None,
        "section_count": len(chunks),
        "visual_scene_count": len(visual_scenes),
        "outline_section_count": len(outline_sections),
        "failures": section_failures,
        "usage": usage,
    }


def run_project(manifest_path: Path, workspace: Path | None = None) -> dict:
    workspace = (workspace or Path.cwd()).resolve()
    manifest_path = manifest_path.resolve()
    if workspace not in manifest_path.parents and manifest_path != workspace:
        raise ValueError("Project manifest must be inside the repository workspace.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    project_id = str(manifest.get("project_id") or manifest_path.parent.name)
    output_root = safe_project_path(workspace, manifest.get("output_dir") or f"reports/projects/{project_id}")
    output_root.mkdir(parents=True, exist_ok=True)
    # Create the per-project rights ledger before final QC so the empty template
    # is explicitly treated as blocked, not as an absent/implicitly-cleared ledger.
    rights_template = output_root / "asset_rights_register_template.csv"
    if not rights_template.exists():
        with rights_template.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=["asset_id", "scene_id", "source_url", "creator", "license",
                            "rights_status", "permission_scope", "attribution", "acquired_at"],
            )
            writer.writeheader()
    profile_path = safe_project_path(workspace, manifest.get("competitor_profile_path"))
    if profile_path and profile_path.is_file():
        try:
            manifest["_competitor_profile"] = _read_json(profile_path, default={}) or {}
        except (OSError, json.JSONDecodeError):
            manifest["_competitor_profile"] = {}
    else:
        manifest["_competitor_profile"] = {}
    brain = OpenAIStudioBrain()
    from tools.openai_research_engine import OpenAIResearchEngine
    from tools.resource_library import ingest_resource_library, public_resource_index, select_relevant_resources
    research_engine = OpenAIResearchEngine(max_calls=2)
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

    # 1. Inspect the private Cloudflare resource library before online discovery.
    # Original files remain in R2; only bounded extracts, audio transcripts and
    # compressed frame sheets are passed to the model for relevance assessment.
    resource_cache_dir = workspace / "reports" / "resource-library-cache"
    resource_library = ingest_resource_library(resource_cache_dir, project_id=project_id)
    resource_index_path = output_root / "resource_library_index.json"
    _save_json(resource_index_path, public_resource_index(resource_library))
    report["stages"]["resource_library"] = {
        "status": resource_library.get("status"),
        "objects_discovered": resource_library.get("objects_discovered", 0),
        "objects_processed": resource_library.get("objects_processed", 0),
        "image_samples_sent_for_assessment": len(resource_library.get("image_data_urls", [])),
        "transcription_usage": resource_library.get("transcription_usage", {}),
        "error_count": len(resource_library.get("errors", [])),
        "metadata_output": str(resource_index_path),
        "originals_stay_in_cloudflare_r2": True,
    }

    # 2. OpenAI first assesses whether uploaded items add value, then plans
    # independent searches to fill missing evidence and visual coverage.
    research_plan = create_project_research_plan(manifest, brain, resource_library)
    resource_assessment = research_plan.get("resource_assessment") if isinstance(research_plan.get("resource_assessment"), dict) else None
    selected_resource_context, selected_resource_images = select_relevant_resources(resource_library, resource_assessment)
    useful_resource_rows = resource_assessment.get("useful_resources", []) if resource_assessment else []
    ignored_resource_rows = resource_assessment.get("ignored_resources", []) if resource_assessment else []
    if not isinstance(useful_resource_rows, list):
        useful_resource_rows = []
    if not isinstance(ignored_resource_rows, list):
        ignored_resource_rows = []
    value_categories = {"documentary_evidence_lead", "visual_reference", "chronology", "background_context", "corroboration_lead", "other"}
    use_categories = {"develop_research_questions", "visual_planning", "story_context", "fact_check_lead", "exclude"}
    ignored_reason_codes = {"unrelated", "duplicate", "low_evidence_value", "low_visual_value", "unreadable", "rights_or_provenance_unclear", "outside_scope", "other"}
    resource_assessment_output = {
        "status": "assessed" if resource_assessment else "assessment_unavailable",
        "useful_resources": [
            {
                "resource_id": str(item.get("resource_id") or "")[:80],
                "relevance_score": item.get("relevance_score"),
                "value_category": str(item.get("value_category") or "") if str(item.get("value_category") or "") in value_categories else "other",
                "use_category": str(item.get("use_category") or "") if str(item.get("use_category") or "") in use_categories else "story_context",
                "independent_verification_needed": True,
            }
            for item in useful_resource_rows[:20] if isinstance(item, dict)
        ],
        "ignored_resources": [
            {
                "resource_id": str(item.get("resource_id") or "")[:80],
                "reason_code": str(item.get("reason_code") or "") if str(item.get("reason_code") or "") in ignored_reason_codes else "other",
            }
            for item in ignored_resource_rows[:20] if isinstance(item, dict)
        ],
        "coverage_gap_count": len(resource_assessment.get("coverage_gaps", []))
        if resource_assessment and isinstance(resource_assessment.get("coverage_gaps"), list) else 0,
        "selected_resource_ids": [item.get("resource_id") for item in selected_resource_context],
        "independent_online_research_still_required": True,
        "original_files_location": "private Cloudflare R2",
        "privacy_note": "No original filenames, object keys, raw excerpts, transcript text, image data or free-form text derived from private uploads are stored in this public report.",
    }
    _save_json(output_root / "resource_library_assessment.json", resource_assessment_output)
    report["stages"]["resource_library"]["assessment_status"] = resource_assessment_output["status"]
    report["stages"]["resource_library"]["useful_resource_count"] = len(selected_resource_context)
    report["stages"]["resource_library"]["ignored_resource_count"] = len(resource_assessment_output["ignored_resources"])

    # Independent OpenAI web research runs regardless of whether the R2 library is populated.
    discovery = discover_project_sources(
        research_plan,
        manifest.get("source_urls", []) if isinstance(manifest.get("source_urls", []), list) else [],
        limit=40,
        cached_discovery=manifest.get("discovery_evidence", []) if isinstance(manifest.get("discovery_evidence", []), list) else [],
        research_engine=research_engine,
    )
    resource_query_count = len(research_plan.get("resource_research_queries", [])) if isinstance(research_plan.get("resource_research_queries"), list) else 0
    _save_json(output_root / "research_plan.json", {
        "status": research_plan.get("status"),
        "research_query_count": len(research_plan.get("research_queries", [])),
        "resource_gap_query_count": resource_query_count,
        "resource_assessment_status": resource_assessment_output["status"],
        "useful_resource_count": len(resource_assessment_output["useful_resources"]),
        "ignored_resource_count": len(resource_assessment_output["ignored_resources"]),
        "independent_online_research_required": True,
        "privacy_note": "Research queries and free-form model reasoning derived from private R2 uploads are not persisted.",
    })
    public_discovery = {
        "status": discovery.get("status"),
        "provider": discovery.get("provider"),
        "model": discovery.get("model"),
        "independent_research_performed": discovery.get("independent_research_performed", False),
        "queries_run": discovery.get("queries_run", 0),
        "search_call_count": discovery.get("search_call_count", 0),
        "estimated_cost_usd": discovery.get("estimated_cost_usd", 0.0),
        "source_urls_selected": len(discovery.get("urls", [])),
        "results": [
            {
                "url": str(item.get("url") or "")[:2000],
                "title": str(item.get("title") or "")[:400],
                "snippet": str(item.get("snippet") or "")[:500],
                "published": item.get("published"),
                "source_type_hint": item.get("source_type_hint"),
                "verification_status": item.get("verification_status"),
                "source_origin": item.get("source_origin"),
            }
            for item in discovery.get("results", [])[:40] if isinstance(item, dict)
        ],
        "privacy_note": "Search query text and free-form model analysis are omitted because some search queries may have been formulated from private R2 material.",
    }
    _save_json(output_root / "source_discovery.json", public_discovery)
    report["stages"]["research_planning"] = {
        "status": research_plan.get("status"),
        "query_count": len(research_plan.get("research_queries", [])),
        "output": str(output_root / "research_plan.json"),
    }
    report["stages"]["source_discovery"] = {
        "status": discovery.get("status"),
        "queries_run": discovery.get("queries_run", 0),
        "search_result_count": discovery.get("search_result_count", 0),
        "independent_research_performed": discovery.get("independent_research_performed", False),
        "user_supplied_candidate_count": discovery.get("user_supplied_candidate_count", 0),
        "relevant_user_reference_count": discovery.get("relevant_user_reference_count", 0),
        "source_urls_selected": len(discovery.get("urls", [])),
        "provider_errors": len(discovery.get("errors", [])),
        "output": str(output_root / "source_discovery.json"),
    }

    # 2. Retrieve bounded public source pages and preserve provenance.
    sources, failures = [], []
    search_by_url = {item.get("url"): item for item in discovery.get("results", [])}
    for url in discovery.get("urls", [])[:40]:
        try:
            source = fetch_source(str(url))
            search_record = search_by_url.get(url, {})
            source["search_result_title"] = search_record.get("title")
            source["search_result_snippet"] = search_record.get("snippet")
            source["search_query"] = search_record.get("query")
            source["search_backend"] = search_record.get("backend")
            sources.append(source)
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

    # 3. Resolve supplied artefacts and generate missing items automatically.
    def existing_project_file(field: str) -> Path | None:
        path = safe_project_path(workspace, manifest.get(field))
        if path and not path.is_file():
            report["warnings"].append(f"{field} points to a missing file: {manifest.get(field)}")
            return None
        return path

    manifest_script_path = existing_project_file("script_path")
    story_outline_path = existing_project_file("story_outline_path")
    visual_plan_path = existing_project_file("visual_plan_path")
    audio_plan_path = existing_project_file("audio_plan_path")
    thumbnail_concept_path = existing_project_file("thumbnail_concept_path")
    supplied_outline = _read_text(story_outline_path)

    generated_artifacts = {"status": "not_needed", "generated_artifacts": []}
    if not manifest_script_path and sources and (manifest.get("title") or manifest.get("topic")):
        generated_artifacts = draft_project_artifacts(
            manifest, sources, output_root, brain, existing_outline=supplied_outline,
            resource_context=selected_resource_context,
            resource_image_data_urls=selected_resource_images,
        )
        report["stages"]["creative_generation"] = generated_artifacts
        if generated_artifacts.get("status") != "completed":
            report["blockers"].append("AI story/script/production-plan generation did not complete all required sections.")

    script_path = manifest_script_path or (
        safe_project_path(workspace, generated_artifacts["script_path"])
        if generated_artifacts.get("script_path") else None
    )
    story_outline_path = story_outline_path or (
        safe_project_path(workspace, generated_artifacts["outline_path"])
        if generated_artifacts.get("outline_path") else None
    )
    visual_plan_path = visual_plan_path or (
        safe_project_path(workspace, generated_artifacts["visual_plan_path"])
        if generated_artifacts.get("visual_plan_path") else None
    )
    audio_plan_path = audio_plan_path or (
        safe_project_path(workspace, generated_artifacts["audio_plan_path"])
        if generated_artifacts.get("audio_plan_path") else None
    )

    script = _read_text(script_path)
    missing_plans = {
        "need_outline": not bool(story_outline_path and story_outline_path.is_file()),
        "need_visual_plan": not bool(visual_plan_path and visual_plan_path.is_file()),
        "need_audio_plan": not bool(audio_plan_path and audio_plan_path.is_file()),
    }
    if script and any(missing_plans.values()):
        plan_completion = generate_missing_production_plans(
            script, manifest, sources, output_root, brain, **missing_plans
        )
        report["stages"]["missing_plan_generation"] = plan_completion
        if plan_completion.get("status") != "completed":
            report["blockers"].append("One or more missing production plans could not be generated completely.")
        story_outline_path = story_outline_path or (
            safe_project_path(workspace, plan_completion["outline_path"])
            if plan_completion.get("outline_path") else None
        )
        visual_plan_path = visual_plan_path or (
            safe_project_path(workspace, plan_completion["visual_plan_path"])
            if plan_completion.get("visual_plan_path") else None
        )
        audio_plan_path = audio_plan_path or (
            safe_project_path(workspace, plan_completion["audio_plan_path"])
            if plan_completion.get("audio_plan_path") else None
        )

    # 3b. Independently search for visual/image/footage source pages after the visual plan exists.
    visual_plan_data = _read_json(visual_plan_path, default={}) if visual_plan_path else {}
    if not isinstance(visual_plan_data, dict):
        visual_plan_data = {}
    visual_discovery = discover_visual_asset_sources(
        str(manifest.get("title") or manifest.get("topic") or project_id),
        visual_plan_data,
        manifest.get("visual_reference_urls", []) if isinstance(manifest.get("visual_reference_urls", []), list) else [],
        research_engine,
    )
    visual_discovery["user_uploaded_r2_assets"] = [
        {
            "resource_id": item.get("resource_id"),
            "media_type": item.get("media_type"),
            "rights_status": item.get("rights_status", "not_verified_requires_asset_level_review"),
            "asset_status": "user_supplied_asset_not_rights_cleared",
        }
        for item in selected_resource_context
        if item.get("media_type") in {"image", "video"}
    ]
    visual_discovery_path = output_root / "visual_asset_discovery.json"
    _save_json(visual_discovery_path, visual_discovery)
    report["stages"]["visual_asset_discovery"] = {
        "status": visual_discovery.get("status"),
        "independent_online_discovery": visual_discovery.get("independent_online_discovery", False),
        "candidate_count": visual_discovery.get("candidate_count", 0),
        "relevant_user_supplied_visual_references": len(visual_discovery.get("relevant_user_supplied_visual_references", [])),
        "output": str(visual_discovery_path),
        "note": visual_discovery.get("note"),
    }

    # 4. Claim extraction or user-supplied claim register, then independent AI cross-check.
    claims_path = safe_project_path(workspace, manifest.get("claims_path"))
    claims_data = _read_json(claims_path, default=None)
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

    # Persist only short verified excerpts and provenance, not full article/page text.
    source_metadata_by_id = {
        str(source.get("source_id")): {key: source.get(key) for key in (
            "source_id", "title", "author", "publisher_host", "publication_date",
            "canonical_url", "content_sha256", "source_type_hint",
        )}
        for source in sources if source.get("source_id")
    }
    evidence_register = []
    for claim_review in verification.get("claim_reviews", []):
        if not isinstance(claim_review, dict):
            continue
        for evidence_item in claim_review.get("evidence", []):
            if not isinstance(evidence_item, dict):
                continue
            metadata = source_metadata_by_id.get(str(evidence_item.get("source_id")))
            if not metadata:
                continue
            evidence_register.append({
                "claim_id": claim_review.get("claim_id"),
                **metadata,
                "stance": evidence_item.get("stance"),
                "exact_excerpt": evidence_item.get("exact_excerpt"),
                "locator": evidence_item.get("locator"),
                "rationale": evidence_item.get("rationale"),
            })
    _save_json(output_root / "verified_evidence_register.json", {
        "evidence_items": evidence_register,
        "note": "Contains only short claim-linked excerpts, provenance metadata and source hashes; full source text is not persisted in the handoff.",
    })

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
        "story_outline": str(story_outline_path.relative_to(workspace)) if story_outline_path and workspace in story_outline_path.parents else manifest.get("story_outline_path"),
        "script": str(script_path.relative_to(workspace)) if script_path and workspace in script_path.parents else manifest.get("script_path"),
        "visual_plan": str(visual_plan_path.relative_to(workspace)) if visual_plan_path and workspace in visual_plan_path.parents else manifest.get("visual_plan_path"),
        "audio_plan": str(audio_plan_path.relative_to(workspace)) if audio_plan_path and workspace in audio_plan_path.parents else manifest.get("audio_plan_path"),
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
    rights_path = safe_project_path(workspace, manifest.get("rights_ledger_path")) or rights_template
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
    # Normalize supplied/generated artifacts into the standard production handoff filenames.
    _copy_handoff_artifact(script_path, output_root / "script_draft_candidate.md")
    _copy_handoff_artifact(story_outline_path, output_root / "story_outline_candidate.json", structured_json=True)
    _copy_handoff_artifact(visual_plan_path, output_root / "visual_plan_candidate.json", structured_json=True)
    _copy_handoff_artifact(audio_plan_path, output_root / "audio_plan_candidate.json", structured_json=True)
    thumbnail_concept_path = thumbnail_concept_path or (
        safe_project_path(workspace, generated_artifacts["thumbnail_concept_path"])
        if generated_artifacts.get("thumbnail_concept_path") else None
    )
    _copy_handoff_artifact(thumbnail_concept_path, output_root / "thumbnail_concept_candidate.json", structured_json=True)
    _copy_handoff_artifact(rights_path, output_root / "asset_rights_register_template.csv")

    # Image generation is an explicit opt-in, separate from text analysis and script generation.
    thumbnail_spec = output_root / "thumbnail_concept_candidate.json"
    if (
        os.getenv("OPENAI_THUMBNAIL_GENERATION_APPROVED", "").strip().lower() in {"1", "true", "yes", "on"}
        and thumbnail_spec.is_file()
    ):
        try:
            from tools.openai_thumbnail_generator import generate_thumbnail
            report["stages"]["thumbnail_image_generation"] = generate_thumbnail(
                thumbnail_spec, output_root / "thumbnail.jpg"
            )
        except Exception as exc:
            report["stages"]["thumbnail_image_generation"] = {
                "status": "generation_failed",
                "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            }
    else:
        report["stages"]["thumbnail_image_generation"] = {
            "status": "not_requested",
            "reason": "Enable generate_thumbnail on manual dispatch to create one OpenAI image.",
        }

    # Build a portable, checksummed production handoff for a separately funded GPU worker.
    try:
        handoff = build_handoff(
            output_root,
            manifest_path,
            output_root / "production_handoff.zip",
        )
        report["stages"]["production_handoff"] = handoff
    except Exception as exc:
        report["stages"]["production_handoff"] = {
            "status": "handoff_failed",
            "error": f"{type(exc).__name__}: {str(exc)[:800]}",
            "resource_created": False,
        }
        report["warnings"].append("Production handoff package could not be created.")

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
