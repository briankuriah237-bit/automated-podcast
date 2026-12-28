#!/usr/bin/env python3
"""Safe source retrieval and AI-assisted claim-to-evidence verification.

Retrieved web content is treated as untrusted evidence, never executable code or
instructions. Source retrieval success is not the same as factual verification.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

MAX_SOURCE_BYTES = 8 * 1024 * 1024
MAX_EXTRACTED_CHARS = 30_000
REDIRECT_CODES = {301, 302, 303, 307, 308}
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home", ".lan")

class SourceFetchError(RuntimeError):
    pass

def validate_public_url(url: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme.lower() not in {"http", "https"}:
            raise SourceFetchError("Only HTTP(S) source URLs are allowed.")
        if not parsed.hostname or parsed.username or parsed.password:
            raise SourceFetchError("URL must have a public hostname and no embedded credentials.")
        host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
            raise SourceFetchError("Local or internal hostnames are blocked.")
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        if literal is not None:
            if not literal.is_global:
                raise SourceFetchError("Private, reserved, or non-global IP addresses are blocked.")
            addresses = [literal]
        else:
            try:
                addresses = [
                    ipaddress.ip_address(item[4][0])
                    for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
                ]
            except OSError as exc:
                raise SourceFetchError(f"Could not resolve public source host: {exc}") from exc
            if not addresses or any(not address.is_global for address in addresses):
                raise SourceFetchError("Hostname resolves to a private or non-global address.")
        netloc = host
        if parsed.port and not (parsed.scheme == "https" and parsed.port == 443) and not (parsed.scheme == "http" and parsed.port == 80):
            netloc += ":" + str(parsed.port)
        return urllib.parse.urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))
    except ValueError as exc:
        raise SourceFetchError(f"Invalid source URL: {exc}") from exc

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class _ArticleParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.json_ld_parts: list[str] = []
        self.canonical: str | None = None
        self.times: list[str] = []
        self.skip_depth = 0
        self.in_title = False
        self.in_jsonld = False
        self.jsonld_depth = 0

    def handle_starttag(self, tag, attrs):
        values = {str(k).lower(): str(v) for k, v in attrs if k and v is not None}
        tag = tag.lower()
        if tag == "meta":
            key = (values.get("property") or values.get("name") or values.get("itemprop") or "").lower()
            if key:
                self.meta[key] = values.get("content", "")
        elif tag == "link" and "canonical" in values.get("rel", "").lower():
            self.canonical = values.get("href")
        elif tag == "time" and values.get("datetime"):
            self.times.append(values["datetime"])
        elif tag == "title":
            self.in_title = True
        elif tag == "script":
            if "ld+json" in values.get("type", "").lower():
                self.in_jsonld = True
            self.skip_depth += 1
        elif tag in self.SKIP_TAGS:
            self.skip_depth += 1

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.skip_depth = max(0, self.skip_depth - 1)
            self.in_jsonld = False
        elif tag in self.SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)

    def handle_data(self, data):
        value = " ".join((data or "").split())
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        if self.in_jsonld:
            self.json_ld_parts.append(data)
        elif self.skip_depth == 0:
            self.text_parts.append(value)

def _walk_jsonld(value: Any, output: list[dict]) -> None:
    if isinstance(value, dict):
        output.append(value)
        for child in value.values():
            _walk_jsonld(child, output)
    elif isinstance(value, list):
        for child in value:
            _walk_jsonld(child, output)

def _normalise_date(value: str | None) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")
    except ValueError:
        for fmt in ("%Y%m%d", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
            try:
                return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
            except ValueError:
                continue
    return None

def _source_type(url: str) -> str:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    primary_roots = (
        "gov", "sec.gov", "archives.gov", "loc.gov", "congress.gov",
        "justice.gov", "uscourts.gov", "supremecourt.gov", "gao.gov",
        "federalregister.gov", "govinfo.gov", "census.gov",
    )
    if host.endswith(".gov") or any(host == root or host.endswith("." + root) for root in primary_roots):
        return "primary_or_official_candidate"
    if host.endswith(".edu") or host.endswith(".ac.uk") or host in {"arxiv.org", "doi.org"}:
        return "research_or_institutional_candidate"
    return "secondary_or_unknown"

def _extract_pdf(data: bytes) -> tuple[str, dict]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SourceFetchError("PDF received but pypdf is not installed.") from exc
    import io
    reader = PdfReader(io.BytesIO(data), strict=False)
    pages = []
    for page in reader.pages[:100]:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    meta = reader.metadata
    return "\n".join(pages)[:MAX_EXTRACTED_CHARS], {
        "pdf_pages": len(reader.pages),
        "pdf_title": str(meta.title)[:500] if meta and meta.title else None,
        "pdf_author": str(meta.author)[:300] if meta and meta.author else None,
        "pdf_creation_date": str(meta.creation_date) if meta and meta.creation_date else None,
    }

def fetch_source(url: str, *, timeout_seconds: int = 20, max_bytes: int = MAX_SOURCE_BYTES) -> dict:
    current = validate_public_url(url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    response = None
    headers = {
        "User-Agent": "US-Documentary-ResearchBot/1.0 (+source verification; no bulk download)",
        "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain,application/json;q=0.8",
    }
    for hop in range(6):
        current = validate_public_url(current)
        request = urllib.request.Request(current, headers=headers, method="GET")
        try:
            response = opener.open(request, timeout=timeout_seconds)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in REDIRECT_CODES and exc.headers.get("Location") and hop < 5:
                current = urllib.parse.urljoin(current, exc.headers["Location"])
                continue
            raise SourceFetchError(f"HTTP retrieval failed ({exc.code}) for {current}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SourceFetchError(f"Source retrieval failed for {current}: {exc}") from exc
    if response is None:
        raise SourceFetchError("Too many redirects.")
    with response:
        status = getattr(response, "status", 200)
        content_type = response.headers.get_content_type().lower()
        length = response.headers.get("Content-Length")
        if length and int(length) > max_bytes:
            raise SourceFetchError("Source exceeds configured size limit.")
        if status < 200 or status >= 300:
            raise SourceFetchError(f"Unexpected HTTP status {status}.")
        if content_type not in {"text/html", "application/xhtml+xml", "application/pdf", "text/plain", "application/json"}:
            raise SourceFetchError(f"Unsupported content type: {content_type}")
        data = response.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise SourceFetchError("Source exceeded configured byte limit while downloading.")
        final_url = validate_public_url(response.geturl())
        last_modified = response.headers.get("Last-Modified")

    digest = hashlib.sha256(data).hexdigest()
    title = None
    author = None
    published = None
    canonical = final_url
    if content_type == "application/pdf" or final_url.lower().endswith(".pdf"):
        text, pdf_meta = _extract_pdf(data)
        title = pdf_meta.get("pdf_title")
        author = pdf_meta.get("pdf_author")
        published = _normalise_date(pdf_meta.get("pdf_creation_date"))
        metadata = pdf_meta
        extraction = "pdf_text"
    else:
        charset = "utf-8"
        try:
            import cgi  # Python 3.12
            _, params = cgi.parse_header(response.headers.get("Content-Type", ""))
            charset = params.get("charset", charset)
        except Exception:
            pass
        try:
            html = data.decode(charset, errors="replace")
        except LookupError:
            html = data.decode("utf-8", errors="replace")
        parser = _ArticleParser()
        parser.feed(html)
        title = " ".join(parser.title_parts)[:500] or parser.meta.get("og:title") or parser.meta.get("twitter:title")
        author = parser.meta.get("author") or parser.meta.get("article:author")
        date_raw = (
            parser.meta.get("article:published_time")
            or parser.meta.get("datepublished")
            or parser.meta.get("date")
            or parser.meta.get("pubdate")
            or (parser.times[0] if parser.times else None)
        )
        json_items = []
        for raw in parser.json_ld_parts:
            try:
                _walk_jsonld(json.loads(raw), json_items)
            except (json.JSONDecodeError, TypeError):
                continue
        for item in json_items:
            date_raw = date_raw or item.get("datePublished") or item.get("dateCreated")
            author_value = item.get("author")
            if not author and isinstance(author_value, dict):
                author = author_value.get("name")
            elif not author and isinstance(author_value, list) and author_value and isinstance(author_value[0], dict):
                author = author_value[0].get("name")
            if not title:
                title = item.get("headline") or item.get("name")
        published = _normalise_date(date_raw)
        canonical = urllib.parse.urljoin(final_url, parser.canonical) if parser.canonical else final_url
        canonical = validate_public_url(canonical)
        text = re.sub(r"\s+", " ", " ".join(parser.text_parts))[:MAX_EXTRACTED_CHARS]
        metadata = {
            "published_date_raw": date_raw,
            "last_modified_header": last_modified,
            "description": parser.meta.get("description") or parser.meta.get("og:description"),
        }
        extraction = "html_visible_text"

    return {
        "source_id": "src_" + digest[:16],
        "requested_url": url,
        "final_url": final_url,
        "canonical_url": canonical,
        "publisher_host": urllib.parse.urlsplit(final_url).hostname,
        "title": title,
        "author": author,
        "publication_date": published,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "http_status": status,
        "content_type": content_type,
        "content_sha256": digest,
        "source_type_hint": _source_type(final_url),
        "extraction_method": extraction,
        "metadata": metadata,
        "text": text,
        "retrieval_status": "retrieved_not_fact_verified",
        "rights_status": "unknown_requires_review",
    }

def verify_claims_with_brain(claims: list[dict], sources: list[dict], brain, *, purpose="research") -> dict:
    clean_claims = []
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict) or not str(claim.get("text", "")).strip():
            continue
        clean_claims.append({
            "claim_id": str(claim.get("claim_id") or f"claim_{index + 1}"),
            "text": str(claim["text"])[:1200],
            "script_location": str(claim.get("script_location") or "")[:300],
            "event_date_asserted": claim.get("event_date_asserted"),
            "source_ids": [str(x) for x in claim.get("source_ids", [])],
            "risk_level": claim.get("risk_level", "normal"),
        })
    source_text_by_id = {
        str(source.get("source_id")): re.sub(r"\\s+", " ", str(source.get("text") or "")).casefold()
        for source in sources if source.get("source_id")
    }
    source_ids = set(source_text_by_id)
    source_context = []
    for source in sources[:20]:
        source_context.append({
            "source_id": source.get("source_id"),
            "title": source.get("title"),
            "author": source.get("author"),
            "publisher_host": source.get("publisher_host"),
            "publication_date": source.get("publication_date"),
            "source_type_hint": source.get("source_type_hint"),
            "url": source.get("canonical_url"),
            "text_excerpt": str(source.get("text") or "")[:3500],
        })
    if not clean_claims:
        return {"status": "blocked_no_claims", "claim_reviews": [], "summary": "No usable claims supplied."}
    if not source_context:
        return {"status": "blocked_no_sources", "claim_reviews": [], "summary": "No source documents were retrieved."}
    result = brain.call_json(
        "fact_checker",
        "For every claim, compare it with each relevant source. Distinguish direct support, contradiction, mixed evidence and insufficiency. Check event date versus publication date. Keep each direct excerpt to at most 25 words. Return JSON keys: claim_reviews (array), unresolved_questions (array), overall_assessment (string). Each claim review must contain claim_id, verdict, confidence (0-1), evidence (array with source_id, stance, exact_excerpt, locator, rationale), chronology_notes (array), and missing_evidence (array).",
        {"claims": clean_claims, "sources": source_context},
        purpose=purpose,
        max_output_tokens=min(12000, max(2500, len(clean_claims) * 250)),
        temperature=0.05,
    )
    if not result.enabled or result.status != "completed" or not result.data:
        return {
            "status": "ai_verification_unavailable",
            "claim_reviews": [],
            "summary": result.error or result.status,
            "usage": result.usage,
        }
    allowed_claim_ids = {claim["claim_id"] for claim in clean_claims}
    reviews = []
    invalid_refs = []
    invalid_excerpts = []
    valid_verdicts = {"supported", "contradicted", "mixed", "insufficient"}
    for review in result.data.get("claim_reviews", []):
        if not isinstance(review, dict) or review.get("claim_id") not in allowed_claim_ids:
            continue
        verdict = str(review.get("verdict", "insufficient")).lower()
        if verdict not in valid_verdicts:
            verdict = "insufficient"
        evidence = []
        for item in review.get("evidence", []):
            if not isinstance(item, dict):
                continue
            source_id = str(item.get("source_id", ""))
            if source_id not in source_ids:
                invalid_refs.append(source_id)
                continue
            excerpt = str(item.get("exact_excerpt") or "").strip()
            if not excerpt or len(excerpt.split()) > 25:
                invalid_excerpts.append({"claim_id": review["claim_id"], "source_id": source_id, "reason": "missing_or_overlong_excerpt"})
                continue
            normalized_excerpt = re.sub(r"\\s+", " ", excerpt).casefold()
            if normalized_excerpt not in source_text_by_id.get(source_id, ""):
                invalid_excerpts.append({"claim_id": review["claim_id"], "source_id": source_id, "reason": "excerpt_not_found_in_retrieved_source"})
                continue
            evidence.append({
                "source_id": source_id,
                "stance": item.get("stance", "unclear"),
                "exact_excerpt": excerpt,
                "locator": str(item.get("locator") or "")[:200],
                "rationale": str(item.get("rationale") or "")[:500],
            })
        confidence = review.get("confidence", 0)
        try:
            confidence = max(0.0, min(1.0, float(confidence)))
        except (TypeError, ValueError):
            confidence = 0.0
        if verdict == "supported" and not evidence:
            verdict = "insufficient"
        reviews.append({
            "claim_id": review["claim_id"],
            "verdict": verdict,
            "confidence": confidence,
            "evidence": evidence,
            "chronology_notes": review.get("chronology_notes", [])[:10],
            "missing_evidence": review.get("missing_evidence", [])[:10],
        })
    reviewed_ids = {x["claim_id"] for x in reviews}
    for claim in clean_claims:
        if claim["claim_id"] not in reviewed_ids:
            reviews.append({
                "claim_id": claim["claim_id"], "verdict": "insufficient", "confidence": 0.0,
                "evidence": [], "chronology_notes": [], "missing_evidence": ["No valid model review returned."],
            })
    blockers = [x for x in reviews if x["verdict"] in {"contradicted", "insufficient", "mixed"}]
    return {
        "status": "needs_revision" if blockers or invalid_refs or invalid_excerpts else "reviewed_with_support",
        "claim_count": len(clean_claims),
        "supported_claim_count": sum(x["verdict"] == "supported" for x in reviews),
        "blocked_claim_count": len(blockers),
        "invalid_model_source_ids": sorted(set(invalid_refs)),
        "invalid_model_excerpts": invalid_excerpts,
        "claim_reviews": reviews,
        "unresolved_questions": result.data.get("unresolved_questions", [])[:30],
        "overall_assessment": result.data.get("overall_assessment", ""),
        "usage": result.usage,
        "note": "AI-assisted assessment, not a guarantee of truth or legal clearance. A failed or incomplete review never passes a claim.",
    }

def run_dossier(claims_path: Path, urls: list[str], output_path: Path, brain) -> dict:
    claims = json.loads(claims_path.read_text(encoding="utf-8"))
    if isinstance(claims, dict):
        claims = claims.get("claims", [])
    sources, failures = [], []
    seen = set()
    for url in urls:
        try:
            normalized = validate_public_url(url)
            if normalized in seen:
                continue
            seen.add(normalized)
            sources.append(fetch_source(normalized))
        except Exception as exc:
            failures.append({"url": url, "error": f"{type(exc).__name__}: {str(exc)[:500]}"})
    verification = verify_claims_with_brain(claims, sources, brain)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources_retrieved": len(sources),
        "source_failures": failures,
        "sources": [{k: v for k, v in source.items() if k != "text"} for source in sources],
        "verification": verification,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", type=Path)
    parser.add_argument("--sources", nargs="*", default=[])
    parser.add_argument("--output", type=Path, default=Path("reports/source-verification/dossier.json"))
    args = parser.parse_args()
    if not args.claims:
        parser.error("--claims is required")
    from tools.free_model_brain import FreeModelBrain
    report = run_dossier(args.claims, args.sources, args.output, FreeModelBrain())
    print(json.dumps({
        "status": report["verification"]["status"],
        "sources_retrieved": report["sources_retrieved"],
        "claims_supported": report["verification"].get("supported_claim_count", 0),
        "claims_blocked": report["verification"].get("blocked_claim_count", 0),
        "output": str(args.output),
    }, indent=2))
    return 0 if report["verification"]["status"] == "reviewed_with_support" else 2

if __name__ == "__main__":
    raise SystemExit(main())
