#!/usr/bin/env python3
"""Autonomous weekly documentary-topic scout using free public search + Qwen 7B.

Only creates a project manifest when a story has enough distinct public source
leads, a defensible original angle, and a high provisional evidence-feasibility
score. The downstream project workflow performs actual source retrieval and
claim-level verification before any script can pass.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from tools.free_model_brain import FreeModelBrain
from tools.source_verification import validate_public_url

SEARCH_QUERIES = [
    "United States company collapse investigation court filings SEC annual report timeline",
    "American business empire rise and fall biography primary sources archives",
    "historic US corporate scandal court records regulatory findings settlement investigation",
    "United States industrial disaster investigation NTSB report official records history",
    "American technology company failure bankruptcy filings founder decisions history",
    "US financial fraud case court sentencing SEC enforcement official documents historical",
    "American public institution failure investigation congressional hearing government report",
    "US historical mystery public records court documents archive investigation",
    "American founder biography company downfall original interviews filings timeline",
    "United States corporate turnaround collapse historical investigation primary documents",
]

def _search_public_results(max_per_query: int = 5, pause: float = 0.15) -> dict:
    try:
        from ddgs import DDGS
        client = DDGS()
    except Exception as exc:
        return {"status": "provider_unavailable", "results": [], "errors": [str(exc)[:400]], "outcomes": []}
    results = {}
    errors, outcomes = [], []
    with client:
        for query in SEARCH_QUERIES:
            rows, used = [], None
            provider_failures = []
            for backend in ("bing", "brave", "duckduckgo"):
                try:
                    attempt = list(client.text(query, max_results=max_per_query, region="us-en", backend=backend) or [])
                    if attempt:
                        rows, used = attempt, backend
                        break
                except Exception as exc:
                    if "no results found" not in str(exc).lower():
                        provider_failures.append({
                            "backend": backend,
                            "error": f"{type(exc).__name__}: {str(exc)[:250]}",
                        })
            added = 0
            for row in rows:
                if not isinstance(row, dict):
                    continue
                raw_url = row.get("href") or row.get("url")
                if not raw_url:
                    continue
                try:
                    url = validate_public_url(str(raw_url))
                except Exception:
                    continue
                host = urlsplit(url).hostname or ""
                item = {
                    "url": url,
                    "host": host,
                    "title": str(row.get("title") or "")[:350],
                    "snippet": str(row.get("body") or row.get("description") or "")[:700],
                    "query": query,
                    "backend": used,
                    "source_type_hint": "primary_or_official_candidate" if host.endswith(".gov") else "secondary_or_unknown",
                }
                prior = results.get(url)
                if not prior or len(item["snippet"]) > len(prior["snippet"]):
                    results[url] = item
                added += 1
            outcomes.append({
                "query": query,
                "status": "ok" if rows else "error" if provider_failures else "empty",
                "result_count": len(rows),
                "normalized_count": added,
                "backend": used,
            })
            errors.extend({"query": query, **failure} for failure in provider_failures)
            time.sleep(pause)
    official = sorted(
        [item for item in results.values() if item["source_type_hint"] == "primary_or_official_candidate"],
        key=lambda item: (bool(item["snippet"]), len(item["snippet"])),
        reverse=True,
    )
    secondary = sorted(
        [item for item in results.values() if item["source_type_hint"] != "primary_or_official_candidate"],
        key=lambda item: (bool(item["snippet"]), len(item["snippet"])),
        reverse=True,
    )
    # Keep a balanced sample: enough original-record leads, but also reporting
    # that identifies specific events/companies rather than generic archives.
    ordered = official[:10] + secondary[:20]
    return {
        "status": "ok" if ordered else "degraded" if errors else "empty",
        "results": ordered[:30],
        "search_result_count": len(results),
        "error_count": len(errors),
        "errors": errors,
        "outcomes": outcomes,
    }

def _load_history(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    history = []
    raw = path.read_text(encoding="utf-8", errors="replace")
    for line in raw.splitlines():
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                history.append(value)
        except json.JSONDecodeError:
            continue
    return history[-100:]

def _normalise_topic(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()

def score_candidate(data: dict, discovered: list[dict], previous: list[dict]) -> tuple[dict | None, str]:
    available = {item["url"]: item for item in discovered}
    selected_urls = []
    for raw in data.get("source_urls", []):
        try:
            url = validate_public_url(str(raw))
        except Exception:
            continue
        if url in available and url not in selected_urls:
            selected_urls.append(url)
    domains = {urlsplit(url).hostname for url in selected_urls}
    if len(selected_urls) < 4 or len(domains) < 3:
        return None, "Candidate needs at least four discovered URLs across three different hosts."
    title = str(data.get("working_title") or "").strip()
    topic = str(data.get("topic") or "").strip()
    angle = str(data.get("defensible_angle") or "").strip()
    question = str(data.get("central_question") or "").strip()
    if min(len(title), len(topic), len(angle), len(question)) < 15:
        return None, "The model did not provide a complete title, topic, angle and central question."
    normalized = _normalise_topic(topic)
    prior_topics = {_normalise_topic(str(item.get("topic") or "")) for item in previous}
    prior_titles = {_normalise_topic(str(item.get("working_title") or "")) for item in previous}
    if normalized in prior_topics or _normalise_topic(title) in prior_titles:
        return None, "Candidate duplicates a previously selected documentary."
    raw_score = data.get("scores") or {}
    dimensions = {
        key: max(0, min(100, int(raw_score.get(key, 0) or 0)))
        for key in ("originality", "audience_demand", "evidence_feasibility", "visual_feasibility", "differentiation")
    }
    overall = round(
        dimensions["originality"] * 0.20
        + dimensions["audience_demand"] * 0.15
        + dimensions["evidence_feasibility"] * 0.35
        + dimensions["visual_feasibility"] * 0.15
        + dimensions["differentiation"] * 0.15
    )
    if overall < 70 or dimensions["evidence_feasibility"] < 65 or dimensions["originality"] < 60:
        return None, f"Candidate did not meet the provisional quality threshold ({overall}/100)."
    official_hosts = {
        item["host"] for item in discovered
        if item["url"] in selected_urls and item["source_type_hint"] == "primary_or_official_candidate"
    }
    if not official_hosts:
        return None, "Candidate has no official/primary-source lead among its selected URLs."
    chosen_results = [available[url] for url in selected_urls]
    return {
        "working_title": title,
        "topic": topic,
        "central_question": question,
        "defensible_angle": angle,
        "time_period": str(data.get("time_period") or "")[:200],
        "known_people_or_entities": [str(x)[:200] for x in data.get("known_people_or_entities", [])[:20]],
        "source_urls": selected_urls,
        "scores": dimensions,
        "overall_score": overall,
        "official_source_hosts": sorted(official_hosts),
        "discovery_evidence": chosen_results,
        "unresolved_unknowns": data.get("unresolved_unknowns", [])[:20],
        "legal_and_fairness_risks": data.get("legal_and_fairness_risks", [])[:20],
        "status": "candidate_requires_project_source_verification",
    }, "Candidate passed provisional screening."

def run_topic_scout(repo_root: Path, *, max_results: int = 5) -> dict:
    repo_root = repo_root.resolve()
    generated_at = datetime.now(timezone.utc)
    project_date = generated_at.strftime("%Y%m%d")
    report_dir = repo_root / "reports" / "topic-scout"
    history_path = report_dir / "selected_topics.jsonl"
    history = _load_history(history_path)
    previous = _search_public_results(max_per_query=max_results)
    if len(previous.get("results", [])) < 8:
        report = {
            "status": "blocked_insufficient_search_results",
            "generated_at": generated_at.isoformat(timespec="seconds"),
            "search": previous,
            "project_manifest": None,
        }
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "latest_topic_scout.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    brain = FreeModelBrain()
    try:
        model_task = (
            "Select ONE specific evergreen US investigative documentary opportunity from the supplied public search leads. "
            "Prefer a named company, person, event or institution with a documented rise/fall, scandal, failure or turning point. "
            "Do not select a generic archive, directory or broad topic. Never state allegations as facts. "
            "Return one compact JSON object only with keys: working_title, topic, central_question, defensible_angle, "
            "time_period, known_people_or_entities (array), source_urls (array copied exactly from supplied leads), "
            "scores (object with originality, audience_demand, evidence_feasibility, visual_feasibility, differentiation "
            "as integers 0-100), unresolved_unknowns (array, max 3), legal_and_fairness_risks (array, max 3). "
            "Use at least four distinct source URLs including an official/primary record and independent reporting. "
            "Scores are provisional reasoning, not measured analytics. Do not invent facts or sources."
        )
        model_context = {
            "audience": "United States",
            "channel_style": "20-30 minute investigative news documentary",
            "preferred_runtime_minutes": 25,
            "previously_selected_topics": [
                {"topic": item.get("topic"), "working_title": item.get("working_title")}
                for item in history[-35:]
            ],
            "public_search_leads": [
                {key: item.get(key) for key in ("url", "host", "title", "snippet", "query", "source_type_hint")}
                for item in previous["results"][:16]
            ],
        }
        model_result = brain.call_json(
            "research_director",
            model_task,
            model_context,
            purpose="research",
            max_output_tokens=1100,
            temperature=0.10,
        )
        # A short corrective retry handles reasoning text or an incomplete JSON
        # response without lowering the evidence-selection threshold.
        if model_result.status != "completed" or not model_result.data:
            compact_context = {
                "audience": "United States",
                "instruction": "Select one specific named company/event from these leads. Use only these URLs. Return the compact JSON schema requested; no prose.",
                "previously_selected_topics": [
                    item.get("topic") for item in history[-20:]
                ],
                "public_search_leads": [
                    {key: item.get(key) for key in ("url", "host", "title", "snippet", "source_type_hint")}
                    for item in previous["results"][:10]
                ],
            }
            retry = brain.call_json(
                "research_director",
                "Retry once. Return one compact valid JSON object with working_title, topic, central_question, defensible_angle, time_period, known_people_or_entities, source_urls, scores (originality, audience_demand, evidence_feasibility, visual_feasibility, differentiation), unresolved_unknowns, legal_and_fairness_risks. Use exact supplied source URLs only; choose a specific named story with an official lead and independent reporting. Do not add explanation outside JSON.",
                compact_context,
                purpose="research",
                max_output_tokens=850,
                temperature=0.05,
            )
            if retry.status == "completed" and retry.data:
                model_result = retry
            else:
                # Independent DeepSeek reasoning fallback if both Qwen structured
                # attempts fail. It receives the compact evidence set only.
                backup = brain.call_json(
                    "topic_scout_backup",
                    "Act as an independent skeptical topic-selection reviewer. From these supplied public search leads, choose ONE named US company/person/event with an original evergreen investigative angle. Return one compact JSON object only with keys: working_title, topic, central_question, defensible_angle, time_period, known_people_or_entities, source_urls (at least four exact URLs across at least three hosts, including a .gov/.edu/official source), scores (originality, audience_demand, evidence_feasibility, visual_feasibility, differentiation, all integers 0-100), unresolved_unknowns, legal_and_fairness_risks. Prefer primary records plus independent reporting. Never invent facts, citations or source URLs. If no defensible story is present, return an empty source_urls array.",
                    compact_context,
                    purpose="research",
                    max_output_tokens=1100,
                    temperature=0.05,
                )
                if backup.status == "completed" and backup.data:
                    model_result = backup
        if model_result.status != "completed" or not model_result.data:
            report = {
                "status": "blocked_model_unavailable",
                "generated_at": generated_at.isoformat(timespec="seconds"),
                "error": model_result.error or model_result.status,
                "search": previous,
                "project_manifest": None,
            }
        else:
            candidate, reason = score_candidate(model_result.data, previous["results"], history)
            if not candidate:
                report = {
                    "status": "no_candidate_passed",
                    "generated_at": generated_at.isoformat(timespec="seconds"),
                    "rejection_reason": reason,
                    "model_candidate": model_result.data,
                    "search": previous,
                    "project_manifest": None,
                    "model_usage": model_result.usage,
                }
            else:
                slug = re.sub(r"[^a-z0-9]+", "-", candidate["topic"].casefold()).strip("-")[:42].strip("-")
                project_id = f"auto_{project_date}_{slug or 'investigation'}"
                project_dir = repo_root / "projects" / project_id
                manifest_path = project_dir / "manifest.json"
                if project_dir.exists():
                    report = {
                        "status": "blocked_project_already_exists",
                        "generated_at": generated_at.isoformat(timespec="seconds"),
                        "project_id": project_id,
                        "project_manifest": None,
                    }
                else:
                    project_dir.mkdir(parents=True, exist_ok=False)
                    manifest = {
                        "project_id": project_id,
                        "title": candidate["working_title"],
                        "topic": candidate["topic"],
                        "audience": "United States",
                        "tone": "serious investigative journalism",
                        "angle_hint": candidate["defensible_angle"],
                        "time_period": candidate["time_period"],
                        "known_people_or_entities": candidate["known_people_or_entities"],
                        "target_runtime_minutes": 25,
                        "narration_words_per_minute": 145,
                        "source_urls": candidate["source_urls"],
                        "source_discovery_score": candidate["overall_score"],
                        "source_discovery_dimensions": candidate["scores"],
                        "output_dir": f"reports/projects/{project_id}",
                        "require_subtitles": True,
                        "deep_media_analysis": True,
                        "autonomous_origin": "weekly_free_topic_scout",
                    }
                    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
                    record = {
                        "generated_at": generated_at.isoformat(timespec="seconds"),
                        "project_id": project_id,
                        "topic": candidate["topic"],
                        "working_title": candidate["working_title"],
                        "overall_score": candidate["overall_score"],
                        "source_urls": candidate["source_urls"],
                    }
                    report_dir.mkdir(parents=True, exist_ok=True)
                    with history_path.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    report = {
                        "status": "project_manifest_created",
                        "generated_at": generated_at.isoformat(timespec="seconds"),
                        "candidate": candidate,
                        "project_id": project_id,
                        "project_manifest": str(manifest_path.relative_to(repo_root)),
                        "model_usage": model_result.usage,
                        "downstream": "Commit projects/<id>/manifest.json to trigger Autonomous Documentary Project workflow.",
                    }
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "latest_topic_scout.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    finally:
        brain.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = run_topic_scout(args.repo_root, max_results=args.max_results)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "status": result["status"],
        "project_id": result.get("project_id"),
        "project_manifest": result.get("project_manifest"),
        "rejection_reason": result.get("rejection_reason"),
    }, indent=2))
    return 0 if result["status"] in {"project_manifest_created", "no_candidate_passed", "blocked_insufficient_search_results"} else 2

if __name__ == "__main__":
    raise SystemExit(main())
