#!/usr/bin/env python3
"""Continuous research, audit and safe-repair engine for the documentary studio.

This engine is intentionally CPU-only. It discovers public techniques and evidence,
audits the studio ZIP/repository, records reproducible findings, and performs only
narrow deterministic repairs explicitly listed in SAFE_REPAIRS. It never installs
discovered tools, runs third-party code, downloads media/model weights, edits
production logic autonomously, publishes videos, or launches paid infrastructure.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import statistics
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ENGINE_VERSION = "2.0.0"

PIPELINE = {
    "01_research": [
        "investigative research primary documents source verification triangulation",
        "FOIA public records court filings SEC EDGAR archives congressional records",
        "OSINT geolocation chronology evidence provenance verification tools",
        "documentary research fact checking claim evidence conflict detection",
    ],
    "02_story_development": [
        "documentary story originality demand audience competition scoring framework",
        "long form documentary narrative structure character stakes turning points",
        "YouTube documentary topic demand competition underserved angle research",
    ],
    "03_scriptwriting": [
        "investigative documentary script writing narrative pacing retention techniques",
        "documentary fact checking citations legal review defamation editorial standards",
        "long form video audience retention chapter structure open loops storytelling",
    ],
    "04_visual_research": [
        "historical archival footage public domain image research licensing provenance",
        "documentary visual storytelling maps data visualization evidence graphics",
        "open source image restoration upscaling denoising archival video enhancement",
    ],
    "05_thumbnail_title": [
        "YouTube thumbnail title packaging experiment CTR official creator guidance",
        "documentary thumbnail visual hierarchy typography compositing design research",
        "YouTube title testing audience packaging experiments case study",
    ],
    "06_narration": [
        "expressive text to speech prosody voice quality open source benchmark",
        "speech alignment word timestamps diarization subtitles benchmark research",
        "documentary narration audio performance recording mastering standards",
    ],
    "07_editing": [
        "professional documentary editing workflow pacing J cuts L cuts sound design",
        "FFmpeg video editing color management optical flow interpolation benchmark",
        "open source nonlinear video editor compositing motion graphics pipeline",
        "documentary editing scene rhythm b roll evidence graphics workflow",
    ],
    "08_audio": [
        "documentary audio post production dialogue intelligibility loudness standards",
        "EBU R128 ITU BS.1770 true peak loudness measurement audio mastering",
        "noise reduction room tone dialogue restoration audio quality benchmark",
    ],
    "09_quality_control": [
        "automated video QC black frames freeze detection audio sync silence clipping",
        "video technical quality assurance subtitle accuracy spelling visual defects",
        "automated media validation regression testing render reproducibility",
    ],
    "10_youtube_publishing": [
        "YouTube Data API resumable upload thumbnails captions official documentation",
        "YouTube metadata chapters descriptions accessibility captions publishing",
        "YouTube policies reused repetitive content advertiser friendly guidelines official",
    ],
    "11_analytics_learning": [
        "YouTube Analytics API impressions click through retention audience official",
        "YouTube experiments thumbnail test learn analytics decision framework",
        "documentary channel analytics cohort retention subscriber conversion research",
    ],
    "12_reliability_security": [
        "software supply chain security CI CD dependency pinning SBOM provenance",
        "backup restore disaster recovery immutable backup restore test best practices",
        "AI agent prompt injection sandbox least privilege secure automation",
        "reproducible builds test coverage observability incident postmortem",
    ],
}

VIDEO_QUERIES = [
    "US investigative documentary full documentary deep dive",
    "American company rise and fall business documentary",
    "corporate scandal financial crime investigative documentary USA",
    "American historical mystery biography downfall documentary",
    "technology company failure investigative documentary",
    "US true story investigation long form documentary",
]

# A hostname hint is not proof that a page or claim is correct.
AUTHORITY = {
    "archives.gov": 25, "loc.gov": 25, "courtlistener.com": 24,
    "supremecourt.gov": 25, "uscourts.gov": 25, "justice.gov": 25,
    "sec.gov": 25, "congress.gov": 25, "gao.gov": 25, "census.gov": 25,
    "federalregister.gov": 25, "law.cornell.edu": 22, "govinfo.gov": 25,
    "youtube.com": 18, "support.google.com": 24, "developers.google.com": 24,
    "ffmpeg.org": 24, "ebu.ch": 24, "itu.int": 24, "nist.gov": 25,
    "arxiv.org": 20, "doi.org": 23, "github.com": 14,
    "creativecommons.org": 24, "w3.org": 24, "python.org": 24,
}
PRIMARY_DOMAINS = {
    "archives.gov", "loc.gov", "sec.gov", "congress.gov", "gao.gov",
    "justice.gov", "uscourts.gov", "supremecourt.gov", "govinfo.gov",
    "federalregister.gov", "developers.google.com", "support.google.com",
    "ffmpeg.org", "ebu.ch", "itu.int", "nist.gov", "creativecommons.org",
}
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref_src",
}

STAGE_DIRS = {
    "00_START_HERE", "01_RESEARCH", "02_SCRIPT", "03_VISUALS", "04_AUDIO",
    "05_EDITING", "06_QUALITY_CONTROL", "07_RUNPOD", "08_YOUTUBE",
    "09_RECOVERY", "10_ORCHESTRATION", "11_DISTRIBUTION",
}

# Static indicators are deliberately weak signals. Presence does not prove a feature works.
STAGE_CAPABILITIES = {
    "00_START_HERE": {
        "setup_and_configuration": r"\b(setup|configuration|config|quick.?start)\b",
        "operator_runbook": r"\b(runbook|operator|getting started|usage)\b",
    },
    "01_RESEARCH": {
        "source_register": r"\b(source register|source ledger|source list|bibliography|citation)\b",
        "evidence_and_claim_verification": r"\b(evidence|claim verification|fact.?check|corroborat)\b",
        "primary_record_strategy": r"\b(primary source|court filing|public records|archive|foia)\b",
    },
    "02_SCRIPT": {
        "story_structure": r"\b(outline|narrative|story structure|act [1-3]|chapter)\b",
        "fact_linkage": r"\b(citation|source id|evidence id|fact.?check)\b",
        "retention_design": r"\b(retention|hook|open loop|pacing|audience)\b",
    },
    "03_VISUALS": {
        "visual_asset_workflow": r"\b(visual|asset|image|footage|b.?roll|graphic)\b",
        "rights_and_provenance": r"\b(licen[cs]e|rights|permission|provenance|public domain)\b",
        "thumbnail_packaging": r"\b(thumbnail|cover image|title packaging)\b",
    },
    "04_AUDIO": {
        "narration_workflow": r"\b(narration|voice.?over|text.?to.?speech|tts)\b",
        "sound_mix_and_loudness": r"\b(sound design|mix|loudness|true peak|r128|bs.?1770)\b",
        "caption_alignment": r"\b(subtitle|caption|transcri|word.?level|alignment)\b",
    },
    "05_EDITING": {
        "timeline_and_render": r"\b(timeline|render|ffmpeg|export)\b",
        "motion_and_compositing": r"\b(motion graphic|composit|overlay|animation|keyframe)\b",
        "editorial_pacing": r"\b(pacing|shot|scene|transition|cut)\b",
    },
    "06_QUALITY_CONTROL": {
        "automated_validation": r"\b(validate|validator|quality gate|test suite|regression)\b",
        "audio_video_checks": r"\b(black.?frame|freeze.?frame|audio.?sync|silence|clipping|loudness)\b",
        "approval_and_blocking_gate": r"\b(approval|sign.?off|blocked|gate|reject)\b",
    },
    "07_RUNPOD": {
        "container_or_worker": r"\b(dockerfile|container|entrypoint|worker)\b",
        "gpu_runtime": r"\b(runpod|cuda|gpu|nvidia)\b",
        "cost_or_shutdown_control": r"\b(budget|cost|shutdown|terminate|billing)\b",
    },
    "08_YOUTUBE": {
        "upload_workflow": r"\b(upload|publisher|publishing|resumable)\b",
        "metadata_packaging": r"\b(metadata|description|tags|chapters|thumbnail)\b",
        "captions_and_accessibility": r"\b(caption|subtitle|accessibility|transcript)\b",
    },
    "09_RECOVERY": {
        "backup_workflow": r"\b(backup|snapshot|archive copy)\b",
        "restore_test": r"\b(restore|recovery|disaster recovery)\b",
        "checkpointing": r"\b(checkpoint|resume|state file|manifest)\b",
    },
    "10_ORCHESTRATION": {
        "pipeline_orchestration": r"\b(orchestrat|pipeline|workflow|scheduler)\b",
        "retry_and_resume": r"\b(retry|backoff|resume|idempotent)\b",
        "observability": r"\b(log|metric|telemetry|status|incident)\b",
    },
    "11_DISTRIBUTION": {
        "final_delivery": r"\b(delivery|distribution|release|publish|export)\b",
        "package_metadata": r"\b(metadata|manifest|checksum|version)\b",
        "delivery_validation": r"\b(validate|integrity|quality|verify)\b",
    },
}

def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def _domain(host: str) -> str:
    host = (host or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host

def canonical_url(url: str) -> str | None:
    try:
        parts = urlsplit(str(url).strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            return None
        if parts.username or parts.password:
            return None
        host = _domain(parts.hostname)
        port = parts.port
        netloc = host if not port or (parts.scheme == "https" and port == 443) or (parts.scheme == "http" and port == 80) else f"{host}:{port}"
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")]
        path = parts.path or "/"
        return urlunsplit((parts.scheme.lower(), netloc, path, urlencode(query, doseq=True), ""))
    except (TypeError, ValueError):
        return None

def _authority(host: str) -> int:
    host = _domain(host)
    if host in AUTHORITY:
        return AUTHORITY[host]
    scores = [score for domain, score in AUTHORITY.items() if host.endswith("." + domain)]
    if scores:
        return max(scores)
    if host.endswith(".gov"):
        return 23
    if host.endswith(".edu"):
        return 18
    return 7

def _tokenize(text: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if x not in {
        "the", "and", "for", "with", "from", "that", "this", "how", "what",
        "new", "best", "using", "into", "about", "your", "guide", "research",
    }}

def classify_source(url: str) -> str:
    host = _domain(urlsplit(url).hostname or "")
    if host in PRIMARY_DOMAINS or any(host.endswith("." + d) for d in PRIMARY_DOMAINS):
        return "primary_or_official_candidate"
    if host.endswith(".gov") or host.endswith(".edu") or host in {"arxiv.org", "doi.org"}:
        return "institutional_or_research"
    if host in {"youtube.com", "youtu.be"} or host.endswith(".youtube.com"):
        return "video"
    if host.endswith("github.com"):
        return "code_repository"
    return "secondary_or_unknown"

def score_resource(url: str, title: str, summary: str, query: str, published: str | None = None) -> dict:
    host = _domain(urlsplit(url).hostname or "")
    authority = _authority(host)
    source_type = classify_source(url)
    query_terms = _tokenize(query)
    content_terms = _tokenize(f"{title} {summary}")
    relevance = round(25 * len(query_terms & content_terms) / max(1, len(query_terms)))
    primary = 25 if source_type == "primary_or_official_candidate" else 16 if source_type == "institutional_or_research" else 5
    freshness = 5
    age_days = None
    if published:
        try:
            value = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            age_days = max(0, (datetime.now(timezone.utc) - value.astimezone(timezone.utc)).days)
            freshness = 15 if age_days <= 30 else 12 if age_days <= 180 else 9 if age_days <= 730 else 5
        except (ValueError, TypeError):
            pass
    completeness = min(10, 2 + (4 if title else 0) + (3 if summary else 0) + (1 if published else 0))
    total = min(100, round(authority + primary + relevance + freshness + completeness))
    return {
        "score": total,
        "components": {
            "domain_authority_hint_0_25": authority,
            "source_type_hint_0_25": primary,
            "query_relevance_0_25": relevance,
            "freshness_hint_0_15": freshness,
            "metadata_completeness_0_10": completeness,
        },
        "source_type": source_type,
        "age_days": age_days,
        "scoring_notice": "Heuristic discovery priority only; not evidence verification or endorsement.",
    }

def normalize_resource(area: str, query: str, raw: dict, channel: str) -> dict | None:
    url = canonical_url(raw.get("href") or raw.get("url") or raw.get("content_url") or "")
    if not url:
        return None
    title = str(raw.get("title") or raw.get("name") or "Untitled public result").strip()[:400]
    summary = str(raw.get("body") or raw.get("description") or raw.get("snippet") or "").strip()[:1800]
    published = raw.get("date") or raw.get("published") or raw.get("published_at")
    scoring = score_resource(url, title, summary, query, published)
    return {
        "area": area, "title": title, "summary": summary, "url": url,
        "domain": _domain(urlsplit(url).hostname or ""),
        "search_channel": channel, "search_query": query,
        "published": published, "observed_at": now_utc(),
        **scoring,
        "verification_status": "unverified_lead",
        "rights_status": "unknown_requires_review",
        "adoption_status": "not_approved",
    }

def _retry_call(fn, query: str, limit: int, retries: int = 2, backend: str = "auto"):
    last_error = None
    for attempt in range(retries + 1):
        try:
            rows = list(fn(query, max_results=limit, region="us-en", backend=backend) or [])
            return rows, None
        except Exception as exc:  # provider errors must be reported, never silently swallowed
            message = str(exc)
            # DDGS explicitly raises this when a backend returns no rows.
            # It is an empty result, not a network/provider exception.
            if "no results found" in message.lower():
                return [], None
            last_error = f"{type(exc).__name__}: {message[:350]}"
            if attempt < retries:
                time.sleep(0.4 * (2 ** attempt))
    return [], last_error


def _search_with_fallback(method, query: str, limit: int, backends: list[str]) -> tuple[list[dict], list[dict], str | None]:
    """Try independent documented DDGS backends; retain diagnostics for real provider failures."""
    failures = []
    for backend in backends:
        rows, error = _retry_call(method, query, limit, retries=1, backend=backend)
        if rows:
            return rows, failures, backend
        if error:
            failures.append({"backend": backend, "error": error})
    return [], failures, None

def research_health(areas_with_results: list[str], resource_count: int, error_count: int) -> dict:
    required_areas = max(3, (len(PIPELINE) + 1) // 2)
    covered = len(set(areas_with_results))
    coverage = round(100 * covered / max(1, len(PIPELINE)), 1)
    if resource_count <= 0:
        status = "failed"
    elif error_count > 0 or covered < required_areas:
        status = "degraded"
    else:
        status = "ok"
    return {
        "status": status,
        "coverage_area_count": covered,
        "required_area_count": required_areas,
        "coverage_percent": coverage,
    }


def discover_resources(max_per_query: int = 5, pause: float = 0.12) -> dict:
    try:
        from ddgs import DDGS
    except Exception as exc:
        return {
            "generated_at": now_utc(), "status": "blocked_dependency",
            "resource_count": 0, "resources": [],
            "errors": [{"provider": "ddgs", "error": f"{type(exc).__name__}: {exc}"}],
            "query_outcomes": [],
        }
    resources: dict[str, dict] = {}
    errors, outcomes = [], []
    calls = Counter()
    try:
        client_context = DDGS()
    except Exception as exc:
        return {
            "generated_at": now_utc(), "status": "provider_unavailable",
            "resource_count": 0, "resources": [],
            "errors": [{"provider": "ddgs", "error": f"{type(exc).__name__}: {exc}"}],
            "query_outcomes": [],
        }
    with client_context as client:
        for area, queries in PIPELINE.items():
            for idx, query in enumerate(queries):
                channels = ["text"]
                if idx == 0:
                    channels.append("news")
                for channel in channels:
                    method = getattr(client, channel, None)
                    if method is None:
                        errors.append({"provider": "ddgs", "area": area, "channel": channel, "query": query, "error": "Channel unavailable"})
                        outcomes.append({"area": area, "channel": channel, "query": query, "status": "unavailable", "result_count": 0})
                        continue
                    backends = ["bing", "brave", "duckduckgo"] if channel == "text" else ["bing", "yahoo", "duckduckgo"]
                    rows, backend_failures, successful_backend = _search_with_fallback(
                        method, query, max_per_query, backends
                    )
                    calls[channel] += 1
                    added = 0
                    for raw in rows:
                        if not isinstance(raw, dict):
                            continue
                        item = normalize_resource(area, query, raw, channel)
                        if not item:
                            continue
                        item["search_backend"] = successful_backend
                        key = item["url"]
                        prior = resources.get(key)
                        if prior is None or item["score"] > prior["score"]:
                            resources[key] = item
                        added += 1
                    status = "ok" if rows else "error" if backend_failures else "empty"
                    outcomes.append({
                        "area": area, "channel": channel, "query": query,
                        "status": status, "result_count": len(rows), "normalized_count": added,
                        "successful_backend": successful_backend,
                        "fallback_failures": backend_failures,
                    })
                    for failure in backend_failures:
                        errors.append({
                            "provider": f"ddgs:{failure['backend']}",
                            "area": area, "channel": channel, "query": query,
                            "error": failure["error"],
                        })
                    time.sleep(pause)
    ordered = sorted(resources.values(), key=lambda r: (r["score"], r["area"]), reverse=True)
    areas_found = sorted({r["area"] for r in ordered})
    health = research_health(areas_found, len(ordered), len(errors))
    return {
        "generated_at": now_utc(),
        "engine_version": ENGINE_VERSION,
        **health,
        "mode": "free_public_research_no_gpu",
        "areas_queried": list(PIPELINE),
        "areas_with_results": areas_found,
        "search_calls": dict(calls),
        "resource_count": len(ordered),
        "error_count": len(errors),
        "empty_query_count": sum(1 for x in outcomes if x["status"] == "empty"),
        "resources": ordered,
        "errors": errors,
        "query_outcomes": outcomes,
        "guardrails": [
            "Search results are discovery leads, not verified facts.",
            "Authority and relevance are transparent heuristics, not factual confidence.",
            "Do not download or execute discovered code or models automatically.",
            "Check source dates, original documents, rights, licence, security, cost and compatibility before adoption.",
        ],
    }

def _safe_int(value):
    return int(value) if isinstance(value, (int, float)) and value >= 0 else None

class _YtDlpCollectorLogger:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def debug(self, message):
        return None

    def warning(self, message):
        self.warnings.append(str(message)[:350])

    def error(self, message):
        self.errors.append(str(message)[:350])


def _video_completeness_score(item: dict) -> int:
    fields = ("title", "channel", "channel_url", "published_at", "duration_seconds",
              "views", "likes", "comments", "thumbnail_url")
    return sum(item.get(field) is not None and item.get(field) != "" for field in fields) + (
        3 if item.get("metadata_completeness") == "detail_enriched" else 0
    )


def collect_competitor_videos(max_results: int = 5, detail_limit: int = 2, pause: float = 0.25) -> dict:
    try:
        import yt_dlp
    except Exception as exc:
        return {
            "generated_at": now_utc(), "status": "blocked_dependency",
            "video_count": 0, "videos": [],
            "query_outcomes": [], "errors": [{"provider": "yt-dlp", "error": f"{type(exc).__name__}: {exc}"}],
        }
    videos, errors, outcomes = {}, [], []
    for query in VIDEO_QUERIES:
        row_count = 0
        try:
            collector_logger = _YtDlpCollectorLogger()
            opts = {
                "quiet": True, "no_warnings": True, "logger": collector_logger, "skip_download": True,
                "extract_flat": "in_playlist", "ignoreerrors": True,
                "noplaylist": True, "socket_timeout": 18, "playlistend": max_results,
                "extractor_retries": 2, "retries": 2,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                response = ydl.extract_info(f"ytsearch{max_results}:{query}", download=False)
                entries = (response or {}).get("entries") or []
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    vid = str(entry.get("id") or "").strip()
                    if not vid:
                        continue
                    url = entry.get("url") or entry.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}"
                    item = {
                        "video_id": vid, "url": url,
                        "title": str(entry.get("title") or "")[:400],
                        "channel": str(entry.get("channel") or entry.get("uploader") or "Unknown")[:200],
                        "channel_url": entry.get("channel_url") or entry.get("uploader_url"),
                        "published_at": entry.get("upload_date"),
                        "duration_seconds": _safe_int(entry.get("duration")),
                        "views": _safe_int(entry.get("view_count")),
                        "likes": _safe_int(entry.get("like_count")),
                        "comments": _safe_int(entry.get("comment_count")),
                        "thumbnail_url": entry.get("thumbnail"),
                        "query": query, "observed_at": now_utc(),
                        "metadata_completeness": "search_result_only",
                        "data_scope": "public_metadata_only_no_media_download",
                    }
                    # Enrich only a small sample to avoid excessive requests/rate limits.
                    if row_count < detail_limit:
                        try:
                            detail = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
                            if isinstance(detail, dict):
                                for src, dest in [
                                    ("view_count", "views"), ("like_count", "likes"),
                                    ("comment_count", "comments"), ("duration", "duration_seconds"),
                                    ("upload_date", "published_at"), ("thumbnail", "thumbnail_url"),
                                ]:
                                    value = detail.get(src)
                                    if value is not None:
                                        item[dest] = _safe_int(value) if dest in {"views", "likes", "comments", "duration_seconds"} else value
                                item["metadata_completeness"] = "detail_enriched"
                        except Exception as exc:
                            errors.append({"provider": "yt-dlp-detail", "query": query, "video_id": vid, "error": f"{type(exc).__name__}: {str(exc)[:250]}"})
                    if item["views"] is not None and item["published_at"]:
                        try:
                            dt = datetime.strptime(str(item["published_at"]), "%Y%m%d").replace(tzinfo=timezone.utc)
                            age = max(1, (datetime.now(timezone.utc) - dt).days)
                            item["views_per_day_estimate"] = round(item["views"] / age, 2)
                        except ValueError:
                            item["views_per_day_estimate"] = None
                    item["public_engagement_rate"] = (
                        round(((item["likes"] or 0) + (item["comments"] or 0)) / item["views"], 6)
                        if item["views"] and item["likes"] is not None and item["comments"] is not None else None
                    )
                    item["matched_queries"] = [query]
                    previous_item = videos.get(vid)
                    if previous_item:
                        matched_queries = sorted(set(
                            previous_item.get("matched_queries", [previous_item.get("query")])
                            + item["matched_queries"]
                        ) - {None})
                        if _video_completeness_score(item) > _video_completeness_score(previous_item):
                            item["matched_queries"] = matched_queries
                            videos[vid] = item
                        else:
                            previous_item["matched_queries"] = matched_queries
                            videos[vid] = previous_item
                    else:
                        videos[vid] = item
                    row_count += 1
            for message in collector_logger.errors:
                errors.append({"provider": "yt-dlp", "query": query, "error": message})
            for message in collector_logger.warnings:
                # Preserve warnings as diagnostics without downgrading collection health.
                outcomes.append({"query": query, "status": "warning", "diagnostic": message[:250]})
            outcomes.append({"query": query, "status": "ok" if row_count else "empty", "video_count": row_count})
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc)[:350]}"
            errors.append({"provider": "yt-dlp-search", "query": query, "error": error})
            outcomes.append({"query": query, "status": "error", "video_count": 0, "error": error})
        time.sleep(pause)
    ordered = sorted(videos.values(), key=lambda x: (
        x.get("views_per_day_estimate") or 0, x.get("views") or 0
    ), reverse=True)
    return {
        "generated_at": now_utc(), "engine_version": ENGINE_VERSION,
        "status": "ok" if ordered and not errors else "degraded" if ordered else "failed",
        "source": "yt-dlp public YouTube search metadata",
        "query_count": len(VIDEO_QUERIES), "video_count": len(ordered),
        "videos": ordered, "query_outcomes": outcomes, "errors": errors,
        "limitations": [
            "A zero-result search is a failed collection outcome, not evidence that no competitors exist.",
            "Public metadata does not expose private impressions, CTR, retention, watch time or demographics.",
            "Search samples are not a complete market census.",
            "Views/day is a rough age-normalized estimate, not observed interval growth.",
            "No video/audio media is downloaded.",
        ],
    }

def add_snapshot_deltas(current: dict, previous: dict | None) -> dict:
    old = {x.get("video_id"): x for x in (previous or {}).get("videos", []) if x.get("video_id")}
    deltas = []
    for item in current.get("videos", []):
        before = old.get(item.get("video_id"))
        if not before or not isinstance(item.get("views"), int) or not isinstance(before.get("views"), int):
            continue
        interval = None
        try:
            a = datetime.fromisoformat(item["observed_at"].replace("Z", "+00:00"))
            b = datetime.fromisoformat(before["observed_at"].replace("Z", "+00:00"))
            hours = (a - b).total_seconds() / 3600
            if hours > 0:
                interval = round(hours, 2)
        except (KeyError, TypeError, ValueError):
            pass
        delta = item["views"] - before["views"]
        deltas.append({
            "video_id": item["video_id"], "title": item.get("title"),
            "url": item.get("url"), "channel": item.get("channel"),
            "views_delta": delta, "interval_hours": interval,
            "views_per_hour_observed": round(delta / interval, 2) if interval else None,
        })
    current["snapshot_deltas"] = sorted(deltas, key=lambda x: x["views_per_hour_observed"] or 0, reverse=True)
    return current

SECRET_PATTERNS = [
    ("github_pat_like", re.compile(r"\\bgh[pousr]_[A-Za-z0-9_]{30,}\\b")),
    ("aws_access_key_like", re.compile(r"\\bAKIA[0-9A-Z]{16}\\b")),
    ("openai_key_like", re.compile(r"\\bsk-[A-Za-z0-9]{32,}\\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def scan_python_source(filename: str, source: str) -> list[dict]:
    """Conservative AST/secret-pattern scan; findings require review, never auto-edit."""
    findings = []
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        return [{
            "severity": "high", "code": "python_syntax_error", "file": filename,
            "line": exc.lineno, "message": f"Python syntax error at line {exc.lineno}: {exc.msg}",
        }]
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = fn.id if isinstance(fn, ast.Name) else (
            f"{fn.value.id}.{fn.attr}" if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) else ""
        )
        if name in {"eval", "exec"}:
            findings.append({
                "severity": "medium", "code": "dynamic_code_execution",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": f"Dynamic code execution primitive '{name}' requires review.",
            })
        elif name == "os.system":
            findings.append({
                "severity": "high", "code": "os_system_shell",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": "os.system shell execution requires review.",
            })
        elif name.startswith("subprocess.") and any(
            kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
            for kw in node.keywords
        ):
            findings.append({
                "severity": "high", "code": "subprocess_shell_true",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": "subprocess call enables shell=True; inspect quoting and untrusted-input flow.",
            })
        elif name.startswith("requests.") and any(
            kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False
            for kw in node.keywords
        ):
            findings.append({
                "severity": "high", "code": "tls_verification_disabled",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": "HTTP request disables TLS certificate verification.",
            })
        elif name in {"pickle.load", "pickle.loads"}:
            findings.append({
                "severity": "medium", "code": "pickle_deserialization",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": "Pickle deserialization can execute code; verify input trust boundary.",
            })
        elif name in {"yaml.load", "yaml.unsafe_load"}:
            safe_loader = any(
                kw.arg == "Loader" and isinstance(kw.value, ast.Attribute) and kw.value.attr == "SafeLoader"
                for kw in node.keywords
            )
            if not safe_loader:
                findings.append({
                    "severity": "high", "code": "unsafe_yaml_loader",
                    "file": filename, "line": getattr(node, "lineno", None),
                    "message": "YAML load without an explicit safe loader requires review.",
                })
        elif name == "tempfile.mktemp":
            findings.append({
                "severity": "medium", "code": "insecure_tempfile",
                "file": filename, "line": getattr(node, "lineno", None),
                "message": "tempfile.mktemp can introduce a race; use a securely-created temporary file.",
            })
    for pattern_name, pattern in SECRET_PATTERNS:
        if pattern.search(source):
            findings.append({
                "severity": "critical", "code": "possible_hardcoded_secret",
                "file": filename, "message": f"Possible {pattern_name} found; secret value intentionally omitted.",
            })
    return findings


def audit_archive(path: Path) -> dict:
    findings = []
    result = {
        "generated_at": now_utc(), "archive": path.name,
        "valid_zip": False, "file_count": 0, "python_file_count": 0,
        "test_file_count": 0, "stage_coverage": {},
        "stage_file_samples": {}, "findings": findings,
    }
    if not path.exists():
        findings.append({"severity": "critical", "code": "archive_missing", "message": "Studio archive not found."})
        result["health_score"] = 0
        result["status"] = "needs_attention"
        return result
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                findings.append({"severity": "critical", "code": "zip_crc_failed", "message": f"CRC error in {bad}"})
                result["health_score"] = 0
                result["status"] = "needs_attention"
                return result
            infos = archive.infolist()
            result["file_count"] = len(infos)
            result["valid_zip"] = True
            names = []
            for info in infos:
                p = PurePosixPath(info.filename)
                mode = (info.external_attr >> 16) & 0o170000
                if p.is_absolute() or ".." in p.parts or mode == 0o120000:
                    findings.append({"severity": "critical", "code": "unsafe_archive_path", "message": f"Unsafe ZIP member: {info.filename}"})
                    continue
                names.append(info.filename)
                if info.file_size > 150_000_000:
                    findings.append({"severity": "high", "code": "oversized_archive_member", "message": f"Large archive member: {info.filename}"})
            # The ZIP is often wrapped in one project-root directory. Normalize that
            # prefix so stage discovery works for both flat and wrapped archives.
            raw_names = list(names)
            raw_parts = [PurePosixPath(n).parts for n in raw_names if PurePosixPath(n).parts]
            roots = {parts[0] for parts in raw_parts}
            has_top_level_files = any(len(parts) == 1 for parts in raw_parts)
            normalized_to_original = {n: n for n in raw_names}
            if len(roots) == 1 and not has_top_level_files and next(iter(roots)) not in STAGE_DIRS:
                normalized_to_original = {
                    "/".join(PurePosixPath(n).parts[1:]): n
                    for n in raw_names if len(PurePosixPath(n).parts) > 1
                }
            names = list(normalized_to_original)
            result["python_file_count"] = sum(n.endswith(".py") for n in names)
            result["test_file_count"] = sum("/tests/" in "/" + n or n.startswith("tests/") for n in names if n.endswith(".py"))
            original_info_by_name = {info.filename: info for info in infos}
            info_by_name = {
                normalized: original_info_by_name[original]
                for normalized, original in normalized_to_original.items()
                if original in original_info_by_name
            }
            syntax_checked = 0
            static_findings = []
            for name in [n for n in names if n.endswith(".py")]:
                info = info_by_name.get(name)
                if not info or info.file_size > 10_000_000:
                    continue
                try:
                    source = archive.read(info.filename).decode("utf-8", errors="replace")
                    syntax_checked += 1
                    for finding in scan_python_source(name, source):
                        # Secrets and dangerous primitives in tests/fixtures are lower risk
                        # than the same pattern in executable production modules.
                        if name.startswith("tests/") and finding["severity"] in {"high", "critical"}:
                            finding["severity"] = "medium"
                            finding["test_fixture_context"] = True
                        static_findings.append(finding)
                except (KeyError, RuntimeError, OSError) as exc:
                    static_findings.append({
                        "severity": "medium", "code": "python_source_unreadable",
                        "file": name, "message": f"Could not read source for static audit: {type(exc).__name__}.",
                    })
            findings.extend(static_findings)
            result["python_static_scan"] = {
                "files_checked": syntax_checked,
                "finding_count": len(static_findings),
                "findings_by_code": dict(Counter(x["code"] for x in static_findings)),
                "assessment": "static_ast_and_pattern_scan_not_a_dynamic_security_test",
            }
            capability_results = {}
            all_capabilities = 0
            found_capabilities = 0
            for stage in sorted(STAGE_DIRS):
                members = [n for n in names if n == stage or n.startswith(stage + "/")]
                files = [n for n in members if not n.endswith("/")]
                result["stage_coverage"][stage] = len(files)
                result["stage_file_samples"][stage] = files[:30]
                if not files:
                    findings.append({"severity": "high", "code": "stage_directory_missing", "stage": stage, "message": f"Expected production stage {stage} is absent or empty."})
                chunks = list(files)
                text_bytes = 0
                for name in files:
                    info = info_by_name.get(name)
                    if not info or info.file_size > 500_000:
                        continue
                    if Path(name).suffix.lower() not in {".py", ".md", ".json", ".yaml", ".yml", ".toml", ".sh", ".txt", ".ini", ".cfg"}:
                        continue
                    if text_bytes >= 4_000_000:
                        break
                    try:
                        decoded = archive.read(info.filename).decode("utf-8", errors="ignore")
                        chunks.append(decoded[:500_000])
                        text_bytes += len(decoded)
                    except (KeyError, RuntimeError, OSError):
                        continue
                searchable = "\n".join(chunks).lower()
                checks = {}
                for capability, pattern in STAGE_CAPABILITIES.get(stage, {}).items():
                    matched = bool(re.search(pattern, searchable, re.IGNORECASE))
                    checks[capability] = matched
                    all_capabilities += 1
                    if matched:
                        found_capabilities += 1
                    else:
                        findings.append({
                            "severity": "low", "code": "capability_not_detected",
                            "stage": stage, "capability": capability,
                            "message": f"Static scan did not detect '{capability}' evidence in {stage}.",
                        })
                capability_results[stage] = {
                    "checks": checks,
                    "matched": sum(checks.values()),
                    "expected": len(checks),
                    "coverage_percent": round(100 * sum(checks.values()) / max(1, len(checks)), 1),
                    "assessment": "static_indicator_only_not_a_functional_test",
                }
            result["stage_capabilities"] = capability_results
            result["stage_capability_coverage_percent"] = round(100 * found_capabilities / max(1, all_capabilities), 1)
            if result["test_file_count"] < 5:
                findings.append({"severity": "high", "code": "thin_test_inventory", "message": "Fewer than five test Python files were found in the archive."})
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        findings.append({"severity": "critical", "code": "archive_unreadable", "message": f"{type(exc).__name__}: {exc}"})
    result["health_score"] = max(0, 100 - 35 * sum(f["severity"] == "critical" for f in findings)
                                 - 15 * sum(f["severity"] == "high" for f in findings)
                                 - 5 * sum(f["severity"] == "medium" for f in findings))
    result["status"] = "healthy" if not findings else "needs_attention"
    return result

def repair_archive(path: Path) -> dict:
    """Apply only the allowlisted stale image-tag fix inside package test files."""
    report = {"generated_at": now_utc(), "archive": path.name, "changed": False, "repairs": [], "blocked": []}
    match = re.search(r"(v\d+\.\d+\.\d+)", path.name)
    if not match or not path.exists():
        report["blocked"].append("Cannot infer target release version from archive name or archive is missing.")
        return report
    target_version = match.group(1)[1:]
    target_tag = "v" + target_version
    try:
        with zipfile.ZipFile(path, "r") as source:
            bad = source.testzip()
            if bad:
                report["blocked"].append(f"Archive CRC check failed at {bad}.")
                return report
            members = [(info, source.read(info.filename)) for info in source.infolist()]
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        report["blocked"].append(f"Archive cannot be safely read: {type(exc).__name__}: {exc}")
        return report

    changed_members = []
    pattern = re.compile(rb"documentary-studio:v(\d+\.\d+\.\d+)")
    for info, data in members:
        name = info.filename
        p = PurePosixPath(name)
        mode = (info.external_attr >> 16) & 0o170000
        if p.is_absolute() or ".." in p.parts or mode == 0o120000:
            report["blocked"].append(f"Unsafe archive member prevents rewrite: {name}")
            return report
        if not (name.startswith("tests/") or "/tests/" in name) or not name.endswith(".py"):
            changed_members.append((info, data))
            continue
        found = pattern.findall(data)
        stale = sorted({v.decode("ascii") for v in found if v.decode("ascii") != target_version})
        if stale:
            if len(stale) > 1:
                report["blocked"].append(f"Multiple stale versions in {name}; manual review required.")
                return report
            old = stale[0]
            data, count = pattern.subn(b"documentary-studio:" + target_tag.encode("ascii"), data)
            if count:
                report["repairs"].append({
                    "file": name, "old_tag": f"documentary-studio:{old}",
                    "new_tag": f"documentary-studio:{target_tag}",
                    "replacement_count": count,
                    "policy": "test expectation only; production behaviour untouched",
                })
        changed_members.append((info, data))
    if not report["repairs"]:
        report["message"] = "No allowlisted deterministic repair was required."
        return report
    temp = path.with_suffix(path.suffix + ".repairing")
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
            for info, data in changed_members:
                cloned = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                cloned.compress_type = info.compress_type if info.compress_type in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED} else zipfile.ZIP_DEFLATED
                cloned.comment = info.comment
                cloned.extra = info.extra
                cloned.external_attr = info.external_attr
                cloned.create_system = info.create_system
                output.writestr(cloned, data)
        with zipfile.ZipFile(temp) as verify:
            bad = verify.testzip()
            if bad:
                raise RuntimeError(f"Repacked archive failed CRC check at {bad}")
        temp.replace(path)
        report["changed"] = True
        report["message"] = "Allowlisted test-only repair applied and new ZIP integrity verified."
    except Exception as exc:
        temp.unlink(missing_ok=True)
        report["blocked"].append(f"Repair output could not be verified: {type(exc).__name__}: {exc}")
    return report

def build_improvement_backlog(research: dict, competitor: dict, archive_audit: dict) -> list[dict]:
    backlog = []
    if competitor.get("video_count", 0) == 0:
        backlog.append({
            "priority": "P0", "area": "competitor_intelligence",
            "problem": "No competitor videos were collected in the latest run.",
            "next_action": "Inspect per-query provider outcomes; test an approved alternative metadata source; keep the run marked degraded until videos are obtained.",
            "auto_fix": False,
        })
    if research.get("error_count", 0) > 0:
        backlog.append({
            "priority": "P1", "area": "research_provider_reliability",
            "problem": f"{research['error_count']} public search requests failed.",
            "next_action": "Use recorded provider/channel/query errors to add retry policy, alternative provider routing and provider-health metrics.",
            "auto_fix": False,
        })
    if research.get("coverage_area_count", len(research.get("areas_with_results", []))) < research.get("required_area_count", 6):
        backlog.append({
            "priority": "P1", "area": "research_coverage",
            "problem": f"Only {research.get('coverage_area_count', len(research.get('areas_with_results', [])))} of {len(PIPELINE)} production areas returned research leads.",
            "next_action": "Use per-query outcomes and provider diagnostics to expand coverage; do not mark the research run healthy until the minimum area coverage is reached.",
            "auto_fix": False,
        })
    for finding in archive_audit.get("findings", []):
        backlog.append({
            "priority": "P0" if finding["severity"] == "critical" else "P1" if finding["severity"] == "high" else "P2",
            "area": finding.get("stage", "studio_package"),
            "problem": finding["message"],
            "next_action": "Inspect the stage implementation and prove the capability with a targeted test or artifact benchmark; static keyword detection alone is not sufficient.",
            "auto_fix": False,
        })
    if research.get("resource_count", 0):
        backlog.append({
            "priority": "P2", "area": "technique_evaluation",
            "problem": "New public techniques and tools require practical evaluation before adoption.",
            "next_action": "Select candidates by evidence quality, rights, security, compatibility and cost; benchmark against the current baseline in an isolated environment.",
            "auto_fix": False,
        })
    return backlog

def build_technique_candidates(resources: dict, limit: int = 60) -> list[dict]:
    """Extract research leads suitable for later tool/technique evaluation."""
    candidates = []
    seen = set()
    for item in resources.get("resources", []):
        url = canonical_url(item.get("url", ""))
        if not url or url in seen:
            continue
        seen.add(url)
        text = f"{item.get('title', '')} {item.get('summary', '')} {url}".lower()
        labels = []
        if any(word in text for word in ("open source", "github", "repository", "framework", "library", "software", "tool", "editor", "model")):
            labels.append("software_or_tool")
        if any(word in text for word in ("benchmark", "evaluation", "dataset", "algorithm", "paper", "study", "research method")):
            labels.append("research_or_benchmark")
        if any(word in text for word in ("workflow", "technique", "method", "tutorial", "strategy", "best practice")):
            labels.append("production_technique")
        if not labels:
            labels.append("reference_for_review")
        candidates.append({
            "title": item.get("title"),
            "url": url,
            "area": item.get("area"),
            "candidate_types": labels,
            "discovery_score": item.get("score", 0),
            "source_type_hint": item.get("source_type"),
            "published": item.get("published"),
            "discovered_at": item.get("observed_at"),
            "evaluation_state": "candidate_only_not_verified",
            "licence_status": "unknown_review_required",
            "security_status": "not_reviewed",
            "compatibility_status": "not_tested",
            "benchmark_status": "not_run",
            "adoption_approved": False,
            "required_next_steps": [
                "Open and verify the original source and publication date.",
                "Confirm licence, terms, provenance and permitted use.",
                "Review dependencies, supply-chain risk and security.",
                "Check hardware/runtime compatibility and full cost.",
                "Benchmark against the current studio baseline in an isolated workspace.",
                "Record results and approve or reject before production adoption.",
            ],
        })
    candidates.sort(key=lambda x: (x["discovery_score"], x["area"] or ""), reverse=True)
    return candidates[:max(0, limit)]


def _normalise_jsonl_history(path: Path) -> int:
    """Repair legacy literal-backslash-n separators without losing valid JSON records."""
    if not path.exists():
        return 0
    raw = path.read_text(encoding="utf-8")
    decoder = json.JSONDecoder()
    cursor = 0
    records = []
    while cursor < len(raw):
        while cursor < len(raw) and raw[cursor].isspace():
            cursor += 1
        if cursor >= len(raw):
            break
        if raw.startswith("\\n", cursor):
            cursor += 2
            continue
        if raw.startswith("\\r\\n", cursor):
            cursor += 4
            continue
        value, end = decoder.raw_decode(raw, cursor)
        if not isinstance(value, dict):
            raise ValueError(f"History record in {path} is not a JSON object at offset {cursor}.")
        records.append(value)
        cursor = end
    canonical = "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in records)
    if canonical != raw:
        temporary = path.with_suffix(path.suffix + ".normalising")
        temporary.write_text(canonical, encoding="utf-8")
        temporary.replace(path)
    return len(records)


def _append_jsonl(path: Path, rows: list[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    _normalise_jsonl_history(path)
    written = 0
    with path.open("a", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            written += 1
    return written


def write_reports(out_dir: Path, resources: dict, videos: dict, audit: dict, repairs: dict | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    previous_path = out_dir / "competitor_videos.json"
    previous = None
    if previous_path.exists():
        try:
            previous = json.loads(previous_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = None
    videos = add_snapshot_deltas(videos, previous)
    backlog = build_improvement_backlog(resources, videos, audit)
    technique_candidates = build_technique_candidates(resources)

    # Preserve append-only observations so recurring sources and performance changes
    # can be measured across days instead of relying only on the latest overwritten file.
    history_dir = out_dir / "history"
    run_time = resources.get("generated_at") or now_utc()
    resource_history = [{
        "run_generated_at": run_time,
        "url": item.get("url"),
        "area": item.get("area"),
        "title": item.get("title"),
        "score": item.get("score"),
        "source_type": item.get("source_type"),
        "search_backend": item.get("search_backend"),
        "published": item.get("published"),
        "observed_at": item.get("observed_at"),
        "verification_status": item.get("verification_status"),
        "rights_status": item.get("rights_status"),
    } for item in resources.get("resources", [])]
    video_history = [{
        "run_generated_at": run_time,
        "video_id": item.get("video_id"),
        "url": item.get("url"),
        "title": item.get("title"),
        "channel": item.get("channel"),
        "views": item.get("views"),
        "likes": item.get("likes"),
        "comments": item.get("comments"),
        "duration_seconds": item.get("duration_seconds"),
        "observed_at": item.get("observed_at"),
    } for item in videos.get("videos", [])]
    _append_jsonl(history_dir / "research_leads.jsonl", resource_history)
    _append_jsonl(history_dir / "competitor_snapshots.jsonl", video_history)
    _append_jsonl(history_dir / "run_history.jsonl", [{
        "generated_at": run_time,
        "engine_version": ENGINE_VERSION,
        "research_status": resources.get("status"),
        "research_resources": resources.get("resource_count", 0),
        "research_areas_covered": resources.get("coverage_area_count", len(resources.get("areas_with_results", []))),
        "research_coverage_percent": resources.get("coverage_percent", 0),
        "research_errors": resources.get("error_count", 0),
        "empty_queries": resources.get("empty_query_count", 0),
        "competitor_status": videos.get("status"),
        "competitor_videos": videos.get("video_count", 0),
        "competitor_errors": len(videos.get("errors", [])),
        "package_health_score": audit.get("health_score"),
        "stage_capability_coverage_percent": audit.get("stage_capability_coverage_percent"),
        "finding_count": len(audit.get("findings", [])),
        "backlog_count": len(backlog),
        "technique_candidate_count": len(technique_candidates),
    }])
    (out_dir / "public_resources.json").write_text(json.dumps(resources, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "competitor_videos.json").write_text(json.dumps(videos, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "studio_package_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "technique_candidates.json").write_text(json.dumps(technique_candidates, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "improvement_backlog.json").write_text(json.dumps(backlog, indent=2, ensure_ascii=False), encoding="utf-8")
    if repairs:
        (out_dir / "repair_report.json").write_text(json.dumps(repairs, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Continuous Documentary Studio Intelligence",
        "",
        f"Generated: {now_utc()}",
        f"Engine version: {ENGINE_VERSION}",
        "",
        "## Run health",
        f"- Public research: {resources.get('status')} — {resources.get('resource_count', 0)} unique leads across {resources.get('coverage_area_count', 0)}/{len(PIPELINE)} areas ({resources.get('coverage_percent', 0)}%); {resources.get('error_count', 0)} provider errors; {resources.get('empty_query_count', 0)} empty queries.",
        f"- Competitor intelligence: {videos.get('status')} — {videos.get('video_count', 0)} public videos; {len(videos.get('errors', []))} errors.",
        f"- Package audit: {audit.get('status')} — structural score {audit.get('health_score', 0)}/100; static capability indicators {audit.get('stage_capability_coverage_percent', 0)}%; {len(audit.get('findings', []))} findings.",
        f"- Prioritized improvement items: {len(backlog)}.",
        "- Compute: standard GitHub-hosted CPU runner; no Runpod resource requested.",
        f"- New technique/tool candidates awaiting validation: {len(technique_candidates)}.",
        "",
        "## Highest-priority improvement backlog",
    ]
    for item in backlog:
        lines.append(f"- **{item['priority']} — {item['area']}**: {item['problem']} Next: {item['next_action']}")
    lines += ["", "## Highest-ranked unverified research leads"]
    for item in resources.get("resources", [])[:20]:
        lines.append(f"- [{item['title']}]({item['url']}) — score {item['score']}/100 ({item['source_type']}); **unverified**; licence/rights unknown.")
    lines += ["", "## Candidate techniques and tools — not yet approved"]
    for candidate in technique_candidates[:12]:
        lines.append(f"- [{candidate['title']}]({candidate['url']}) — {candidate['area']}; {', '.join(candidate['candidate_types'])}; discovery score {candidate['discovery_score']}/100; licence/security/compatibility/benchmark review pending.")
    if not technique_candidates:
        lines.append("- No technique candidates met the current discovery filter.")
    lines += ["", "## Competitor sample"]
    for item in videos.get("videos", [])[:15]:
        lines.append(f"- [{item['title']}]({item['url']}) — {item['channel']}; views {item.get('views') if item.get('views') is not None else 'unavailable'}; observed velocity {item.get('views_per_hour_observed') if item.get('views_per_hour_observed') is not None else 'not yet measurable'}.")
    if not videos.get("videos"):
        lines.append("- No competitor videos retrieved. This run is degraded; no market conclusion should be drawn.")
    lines += ["", "## Package audit findings"]
    for item in audit.get("findings", []):
        lines.append(f"- **{item['severity'].upper()} — {item['code']}**: {item['message']}")
    if not audit.get("findings"):
        lines.append("- No structural findings from the ZIP inventory scan. This is not a substitute for the full test suite or editorial review.")
    lines += [
        "", "## Operating guardrails",
        "- Research results are leads. Verify original documents, authorship, publication dates, claims and contradictions before script use.",
        "- Never copy competitor scripts, thumbnails, footage, music, narration or distinctive creative treatment.",
        "- Discovered dependencies, models and assets are never installed or used automatically.",
        "- Safe automated repair is limited to the explicit allowlist; production-code changes require isolated regression tests and review.",
        "- No paid GPU, external API subscription or publishing action is initiated by this workflow.",
        "",
    ]
    (out_dir / "continuous_improvement_digest.md").write_text("\n".join(lines), encoding="utf-8")
    return {
        "backlog_count": len(backlog),
        "technique_candidate_count": len(technique_candidates),
        "digest": str(out_dir / "continuous_improvement_digest.md"),
    }

def command_run(args) -> int:
    out = Path(args.out_dir)
    resources = discover_resources(args.max_per_query)
    videos = collect_competitor_videos(args.max_videos_per_query, args.detail_limit)
    audit = audit_archive(Path(args.studio_zip)) if args.studio_zip else {
        "generated_at": now_utc(), "status": "not_run",
        "health_score": 0, "findings": [{"severity": "medium", "code": "archive_not_supplied", "message": "Studio ZIP was not supplied to the research run."}],
    }
    repair = None
    summary = write_reports(out, resources, videos, audit, repair)
    result = {
        "engine_version": ENGINE_VERSION,
        "research_status": resources.get("status"),
        "resources": resources.get("resource_count"),
        "research_errors": resources.get("error_count"),
        "competitor_status": videos.get("status"),
        "competitor_videos": videos.get("video_count"),
        "competitor_errors": len(videos.get("errors", [])),
        "archive_audit": audit.get("status"),
        "archive_health_score": audit.get("health_score"),
        **summary,
        "output_directory": str(out),
    }
    print(json.dumps(result, indent=2))
    return 0

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Research, audit the studio ZIP and publish reports.")
    run.add_argument("--out-dir", default="reports/continuous-improvement")
    run.add_argument("--studio-zip", default="")
    run.add_argument("--max-per-query", type=int, default=5)
    run.add_argument("--max-videos-per-query", type=int, default=5)
    run.add_argument("--detail-limit", type=int, default=2)
    run.set_defaults(func=command_run)
    audit = sub.add_parser("audit", help="Audit ZIP integrity, inventory and stage coverage.")
    audit.add_argument("--studio-zip", required=True)
    audit.set_defaults(func=lambda a: (print(json.dumps(audit_archive(Path(a.studio_zip)), indent=2)) or 0))
    repair = sub.add_parser("repair-archive", help="Apply only allowlisted deterministic test expectation repair.")
    repair.add_argument("--studio-zip", required=True)
    repair.set_defaults(func=lambda a: (print(json.dumps(repair_archive(Path(a.studio_zip)), indent=2)) or 0))
    args = parser.parse_args()
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
