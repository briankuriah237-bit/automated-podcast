#!/usr/bin/env python3
"""OpenAI-powered research and public YouTube competitor metadata watch.

Research discovery uses the OpenAI Responses API web_search tool only. Public
YouTube metadata is sampled separately; neither output is treated as verified fact.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

AREAS = {
    "research_strategy": [
        "investigative journalism primary source verification triangulation OSINT methodology",
        "source provenance claim verification archives investigative research tools",
    ],
    "story_scoring": [
        "documentary story development originality audience demand story selection",
        "YouTube documentary topic validation competition audience demand",
    ],
    "thumbnail_strategy": [
        "YouTube thumbnail experiment click through rate official creator guidance",
        "documentary title thumbnail visual communication research",
    ],
    "thumbnail_production": [
        "open source image compositing typography computer vision thumbnail tools",
        "professional photo compositing color grading thumbnail design tutorial",
    ],
    "script_retention": [
        "documentary screenwriting narrative structure retention pacing research",
        "YouTube audience retention storytelling official documentation",
    ],
    "professional_editing": [
        "open source video editing timeline FFmpeg motion graphics documentary",
        "professional documentary sound design mixing loudness color grading workflow",
    ],
    "narration_subtitles": [
        "open source expressive text to speech narration speech recognition subtitles",
        "speech recognition word timestamps subtitle alignment model benchmark",
    ],
    "technical_qc": [
        "automated video quality control black frames silence freeze audio sync",
        "EBU R128 ITU BS.1770 true peak video delivery technical specification",
    ],
    "upload_assistant": [
        "YouTube Data API upload thumbnail captions official documentation",
        "YouTube publishing automation resumable upload reliability",
    ],
    "monetization_analytics": [
        "YouTube Analytics API audience retention impressions click through documentation",
        "YouTube monetization policies reused repetitive content official help",
    ],
    "recovery_security": [
        "3-2-1 backup immutable backups restore test official guidance",
        "AI agent sandbox supply chain security prompt injection software security",
    ],
}

VIDEO_QUERIES = [
    "US investigative documentary deep dive full documentary",
    "American business documentary rise and fall company",
    "investigative journalism documentary corporate scandal financial crime",
    "history mystery biography downfall empire documentary",
    "technology company failure investigative documentary",
    "US true story documentary investigation long form",
]
TRUSTED = {
    "youtube.com": 4, "support.google.com": 5, "developers.google.com": 5,
    "ffmpeg.org": 5, "ebu.ch": 5, "itu.int": 5, "nist.gov": 5,
    "arxiv.org": 4, "github.com": 3, "docs.runpod.io": 5,
    "archives.gov": 5, "loc.gov": 5, "creativecommons.org": 5,
}

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def domain_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host

def classify(url: str, title: str, summary: str) -> str:
    domain = domain_of(url)
    text = f"{title} {summary} {url}".lower()
    if "youtube.com" in domain or "youtu.be" in domain or "video tutorial" in text:
        return "video"
    if domain.endswith("github.com") or "repository" in text:
        return "code_repository"
    if domain.endswith("arxiv.org") or "research paper" in text or "journal" in text:
        return "research_paper"
    if any(x in domain for x in ("docs.", "developers.", "support.")):
        return "official_documentation"
    if domain.endswith(".gov") or domain.endswith(".edu") or domain in {"ebu.ch", "itu.int"}:
        return "institutional_reference"
    return "article_or_other"

def normalize_resource(area: str, query: str, item: dict, channel: str,
                       observed_at: str | None = None) -> dict | None:
    url = str(item.get("href") or item.get("url") or item.get("content_url") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    title = str(item.get("title") or item.get("name") or "Untitled public result").strip()[:300]
    summary = str(item.get("body") or item.get("description") or item.get("snippet") or "").strip()[:1400]
    domain = domain_of(url)
    trust = TRUSTED.get(domain, 2)
    for parent, score in TRUSTED.items():
        if domain.endswith("." + parent):
            trust = max(trust, score)
    keywords = set(re.findall(r"[a-z0-9]{4,}", area.replace("_", " ")))
    relevance = min(5, sum(1 for word in keywords if word in f"{title} {summary}".lower()))
    if classify(url, title, summary) in {"official_documentation", "research_paper", "code_repository"}:
        relevance = min(5, relevance + 1)
    return {
        "area": area, "title": title, "summary": summary, "url": url,
        "domain": domain, "resource_type": classify(url, title, summary),
        "search_channel": channel, "search_query": query,
        "authority_hint": trust, "relevance_hint": relevance,
        "published": item.get("date") or item.get("published") or item.get("published_at"),
        "observed_at": observed_at or utc_now(),
        "verification_status": "unverified_lead",
        "license_status": "unknown_requires_review",
        "implementation_status": "not_approved",
    }

def search_resources(max_per_query: int = 4, pause: float = 0.15) -> dict:
    from tools.openai_research_engine import OpenAIResearchEngine

    engine = OpenAIResearchEngine()
    queries_by_area = {
        area: list(queries)[:max(1, min(int(max_per_query), 6))]
        for area, queries in AREAS.items()
    }
    result = engine.research_sources(
        queries_by_area,
        max_results=min(60, max(12, len(AREAS) * 3)),
        depth="standard",
        search_context_size="high",
    )
    if result.get("status") != "completed":
        return {
            "generated_at": utc_now(),
            "mode": "openai_responses_web_search",
            "status": result.get("status"),
            "areas_covered": list(AREAS),
            "search_calls": {"api_requests": engine.calls_made, "web_search": result.get("search_call_count", 0)},
            "resource_count": 0,
            "error_count": 1,
            "resources": [],
            "errors": [{
                "provider": "openai",
                "error": result.get("reason") or result.get("error") or result.get("status"),
            }],
            "model": result.get("model"),
            "estimated_cost_usd": result.get("estimated_cost_usd", 0.0),
        }

    found: dict[str, dict] = {}
    for raw in result.get("resources", []):
        if not isinstance(raw, dict):
            continue
        area = str(raw.get("area") or "general")
        query = str(raw.get("query") or "")
        item = normalize_resource(area, query, {
            "href": raw.get("url"),
            "title": raw.get("title"),
            "body": raw.get("summary") or raw.get("why_relevant"),
            "date": raw.get("published"),
        }, "openai_web_search")
        if item:
            item["verification_status"] = "unverified_lead"
            item["search_provider"] = "openai"
            found[item["url"]] = item
    ordered = sorted(found.values(), key=lambda item: (
        item["authority_hint"], item["relevance_hint"], item["area"]
    ))
    areas_found = sorted({item["area"] for item in ordered})
    coverage_gaps = result.get("coverage_gaps", [])
    return {
        "generated_at": utc_now(),
        "mode": "openai_responses_web_search",
        "status": "completed" if ordered else "degraded",
        "provider": "openai",
        "model": result.get("model"),
        "areas_covered": list(AREAS),
        "areas_with_results": areas_found,
        "search_calls": {"api_requests": 1, "web_search": result.get("search_call_count", 0)},
        "resource_count": len(ordered),
        "error_count": len(coverage_gaps) if isinstance(coverage_gaps, list) else 0,
        "resources": ordered,
        "errors": [],
        "coverage_gaps": coverage_gaps,
        "usage": result.get("usage", {}),
        "estimated_cost_usd": result.get("estimated_cost_usd"),
        "limits": [
            "OpenAI web-search sources are unverified research leads, not verified facts or endorsements.",
            "Only URLs present in the returned OpenAI web-search source list are accepted.",
            "Fetch and inspect original pages, publication dates and documents before using claims.",
            "Licences, terms, compatibility, cost and security require review before adoption.",
        ],
    }

def safe_int(value):
    return int(value) if isinstance(value, (int, float)) and value >= 0 else None

def normalize_video(info: dict, query: str, observed_at: str | None = None) -> dict | None:
    video_id = str(info.get("id") or "").strip()
    if not video_id:
        return None
    url = str(info.get("webpage_url") or info.get("original_url") or f"https://www.youtube.com/watch?v={video_id}")
    views, likes, comments = safe_int(info.get("view_count")), safe_int(info.get("like_count")), safe_int(info.get("comment_count"))
    upload = str(info.get("upload_date") or "")
    published = f"{upload[:4]}-{upload[4:6]}-{upload[6:8]}" if re.fullmatch(r"\d{8}", upload) else None
    days_old = None
    if published:
        try:
            days_old = max(1, (datetime.now(timezone.utc) - datetime.strptime(published, "%Y-%m-%d").replace(tzinfo=timezone.utc)).days)
        except ValueError:
            pass
    return {
        "video_id": video_id, "url": url, "title": str(info.get("title") or "")[:300],
        "channel": str(info.get("channel") or info.get("uploader") or "Unknown")[:160],
        "channel_url": info.get("channel_url") or info.get("uploader_url"),
        "published_at": published, "duration_seconds": safe_int(info.get("duration")),
        "views": views, "likes": likes, "comments": comments,
        "views_per_day_estimate": round(views / days_old, 2) if views is not None and days_old else None,
        "public_engagement_rate": round(((likes or 0) + (comments or 0)) / views, 6) if views and (likes is not None or comments is not None) else None,
        "thumbnail_url": info.get("thumbnail"), "query": query,
        "observed_at": observed_at or utc_now(),
        "data_scope": "public_metadata_only_no_media_download",
    }

def collect_competitor_videos(max_results: int = 8, pause: float = 0.35) -> dict:
    import yt_dlp
    videos: dict[str, dict] = {}
    errors: list[dict] = []
    for query in VIDEO_QUERIES:
        try:
            opts = {
                "quiet": True, "no_warnings": True, "skip_download": True,
                "extract_flat": False, "ignoreerrors": True, "noplaylist": True,
                "socket_timeout": 15, "playlistend": max_results,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                response = ydl.extract_info(f"ytsearch{max_results}:{query}", download=False)
            for entry in (response or {}).get("entries") or []:
                if isinstance(entry, dict):
                    video = normalize_video(entry, query)
                    if video:
                        previous = videos.get(video["video_id"])
                        if previous is None or (video["views"] or -1) > (previous["views"] or -1):
                            videos[video["video_id"]] = video
        except Exception as exc:
            errors.append({"query": query, "error": str(exc)[:300]})
        time.sleep(pause)
    ordered = sorted(videos.values(), key=lambda x: (x["views_per_day_estimate"] or 0, x["views"] or 0), reverse=True)
    durations = [x["duration_seconds"] for x in ordered if x["duration_seconds"]]
    rates = [x["views_per_day_estimate"] for x in ordered if x["views_per_day_estimate"] is not None]
    return {
        "generated_at": utc_now(), "source": "yt-dlp public YouTube search metadata",
        "query_count": len(VIDEO_QUERIES), "video_count": len(ordered), "videos": ordered,
        "median_duration_minutes": round(statistics.median(durations) / 60, 1) if durations else None,
        "median_estimated_views_per_day": round(statistics.median(rates), 1) if rates else None,
        "errors": errors,
        "limits": [
            "Public counts may be hidden, incomplete, delayed or unavailable.",
            "Private impressions, CTR, retention and audience demographics are not accessible.",
            "The search sample is not a complete market census.",
            "Competitor media and creative assets are not downloaded or copied.",
            "Views per day is a rough estimate, not audience retention or satisfaction.",
        ],
    }

def add_snapshot_deltas(current: dict, previous: dict | None) -> dict:
    old = {x.get("video_id"): x for x in (previous or {}).get("videos", []) if x.get("video_id")}
    deltas = []
    for item in current.get("videos", []):
        before = old.get(item.get("video_id"))
        if not before or not isinstance(item.get("views"), int) or not isinstance(before.get("views"), int):
            continue
        interval_hours = None
        try:
            now_dt = datetime.fromisoformat(item["observed_at"].replace("Z", "+00:00"))
            old_dt = datetime.fromisoformat(before["observed_at"].replace("Z", "+00:00"))
            interval_hours = (now_dt - old_dt).total_seconds() / 3600
        except (KeyError, TypeError, ValueError):
            pass
        deltas.append({
            "video_id": item["video_id"], "title": item["title"], "url": item["url"],
            "channel": item["channel"], "views_delta": item["views"] - before["views"],
            "snapshot_interval_hours": round(interval_hours, 2) if interval_hours and interval_hours > 0 else None,
        })
    current["snapshot_deltas"] = sorted(deltas, key=lambda x: x["views_delta"], reverse=True)
    return current

def write_digest(out_dir: Path, resources: dict, videos: dict) -> None:
    top_resources = sorted(resources.get("resources", []), key=lambda x: (x["authority_hint"], x["relevance_hint"]), reverse=True)[:15]
    top_videos = videos.get("videos", [])[:10]
    lines = [
        "# Daily Documentary Studio Research",
        "",
        f"Generated: {resources['generated_at']}",
        "",
        "## Coverage",
        f"- Research areas: {len(resources['areas_covered'])}",
        f"- Public resources found: {resources['resource_count']}",
        f"- Search errors: {resources['error_count']}",
        f"- Public competitor videos sampled: {videos['video_count']}",
        f"- Competitor metadata errors: {len(videos['errors'])}",
        "- Compute: GitHub-hosted CPU only; no Runpod resources were requested.",
        "",
        "## Highest-ranked public research leads",
    ]
    for item in top_resources:
        lines.append(f"- [{item['title']}]({item['url']}) — {item['area']}; authority hint {item['authority_hint']}/5; unverified.")
    lines += ["", "## Competitor videos with strongest estimated public velocity"]
    for item in top_videos:
        rate = item.get("views_per_day_estimate")
        lines.append(f"- [{item['title']}]({item['url']}) — {item['channel']}; views/day estimate: {rate if rate is not None else 'unavailable'}.")
    lines += [
        "", "## Guardrails",
        "These are discovery signals, not verified findings. Verify original sources, publication dates, claims and rights before use. Do not copy competitor creative work.",
        "Public metadata cannot reveal private CTR, impressions, watch-time retention or audience demographics.",
        "",
    ]
    (out_dir / "daily_research_digest.md").write_text("\n".join(lines), encoding="utf-8")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="reports/daily-self-improvement")
    parser.add_argument("--max-per-query", type=int, default=4)
    parser.add_argument("--max-videos-per-query", type=int, default=8)
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    previous_path = out_dir / "competitor_videos.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else None
    resources = search_resources(max_per_query=args.max_per_query)
    videos = collect_competitor_videos(max_results=args.max_videos_per_query)
    videos = add_snapshot_deltas(videos, previous)
    (out_dir / "public_resources.json").write_text(json.dumps(resources, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "competitor_videos.json").write_text(json.dumps(videos, indent=2, ensure_ascii=False), encoding="utf-8")
    write_digest(out_dir, resources, videos)
    print(json.dumps({
        "status": resources.get("status", "completed"), "mode": "openai_responses_web_search",
        "resources": resources["resource_count"], "videos": videos["video_count"],
        "search_errors": resources["error_count"], "video_errors": len(videos["errors"]),
        "out_dir": str(out_dir),
    }, indent=2))
    return 0 if resources.get("status") in {"completed", "blocked_disabled", "blocked_missing_api_key", "blocked_call_budget"} else 2

if __name__ == "__main__":
    raise SystemExit(main())
