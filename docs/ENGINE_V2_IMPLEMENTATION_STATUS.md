# Continuous Improvement Engine v2 — Implementation Status

Updated: 2026-12-28  
Repository: https://github.com/briankuriah237-bit/automated-podcast  
Engine: `tools/continuous_improvement_engine.py` (v2.0.0)

## What is implemented

- Public web and news discovery across 12 documentary production areas.
- Public YouTube metadata sampling without downloading video/audio media.
- URL canonicalization and de-duplication.
- Explainable discovery ranking using domain authority hints, source type, query relevance, source age and metadata completeness. These are ranking heuristics, not fact confidence.
- Per-query outcome and provider error reporting with bounded retries, explicit empty-result classification, and sequential Bing/Brave/DuckDuckGo or Bing/Yahoo/DuckDuckGo fallback. Each research lead records the search backend that supplied it.
- Competitor metadata collection with duplicate merging that preserves the most complete public record. The daily workflow installs Deno (the documented yt-dlp JavaScript runtime) and no longer makes extra per-video detail requests by default, reducing avoidable bot-check and rate-limit pressure.
- Repeat-snapshot public view-count deltas, including observed change per hour where valid timestamps exist.
- A technique/tool candidate register with source URL, production area, candidate type and discovery score. Candidates remain unverified and not approved until source, licence, security, compatibility, cost and benchmark reviews are completed.
- ZIP integrity/path-safety checks, stage inventory and per-stage file samples, static capability indicators and test inventory.
- A prioritized backlog for zero-result competitor runs, discovery errors, missing stage capability indicators and technique validation.
- A test-only archive repair for a stale release image tag. The repair cannot alter production runtime files; multiple stale tags or unsafe/corrupt archives stop the repair.
- A daily CPU-only GitHub Actions workflow; no Runpod resources are requested.

## Evidence currently available

- A live v2 research run at commit `386d612e7cc26ae0bdf4c43d1536018e9c15d19a` discovered 135 public research leads and 29 competitor video records, with 9 search errors. A later run at commit `675e50fd4c49cd67109b316d58603b7f7cc7bd5f` collected 10 research leads and 29 competitor records; its ZIP inventory scan found all 12 stage directories, 277 files, 107 Python files, 34 test files and 80% static capability-indicator coverage. That run also exposed 47 DDGS no-result responses (misclassified as errors in that version) and six YouTube bot-check/metadata errors. The current code now tries specific alternative search backends and classifies empty results separately, but this fix still needs a fresh run to prove it improves collection.
- The fast engine regression workflow passed at commit `9817b0183a9f78b6d6b1fdde4350bd2b8ff1be9d`: compilation succeeded and **33 engine tests passed**. This includes technique candidate safeguards, backend fallback, provider error classification, minimum research area coverage, stage file inventory, wrapped ZIP handling, and allowlisted archive repair. Engine code did not change after that test commit; subsequent commits adjusted workflow concurrency/retry behaviour.
- The v9.8.0 archive workflow completed successfully at commit `f6125f87cc3ad2e1b5e18049c5bf77063d2f29c9`: 248 package tests passed and 24 subtests passed; FFmpeg/FFprobe installation and JSON/shell validation passed. A subsequent repeat validation at commit `331e0966a6e5d181d8df8efa5fc632d1ba077dfe` also passed and confirmed the archive repair stage and final commit succeeded.
- The package workflow applied and committed the safe test-only release-tag correction. The current v9.8.0 archive has a new Git blob SHA; v9.2.1 and its v9.2.1 root-level documentation have been removed.
- Latest candidate-register and duplicate-record tests are committed, but their newest GitHub test run is queued/pending as of this status note. They must pass before the latest engine revision is called fully validated.

## What remains incomplete

1. Search leads are not verified evidence. The engine does not yet open every candidate page, extract claim-level facts, check primary-source provenance, resolve contradictions or produce a legal/editorial-ready research dossier.
2. Discovery ranks are heuristics. They must not be presented as factual reliability, audience demand or quality scores.
3. YouTube search and metadata access can still be rate-limited or blocked by bot checks. Deno is now installed for yt-dlp's JavaScript challenge support, and expensive detail lookups are disabled by default. The collector samples public metadata only; it cannot see private impressions, CTR, audience retention, watch time or demographics.
4. Stage capability scanning is static text/filename evidence. It does not prove that the feature executes correctly or that a film meets the quality gate. It now emits file samples and missing-capability indicators to allow targeted manual/code review.
5. Stage quality standards are documented in `docs/STAGE_QUALITY_GATES.md`, but artifact-based measures (audio loudness, subtitle alignment, visual-to-script match, final runtime, rights-register completeness, backup restore, YouTube analytics outcomes) are not yet automatically measured by this research engine.
6. Only the narrow archive test-tag repair is automatically applied. Other defects become findings/backlog items. General production-code rewriting is not yet autonomous and is not allowed to bypass test, rights, security, factual or publishing gates.
7. There is no free unlimited LLM reasoning or code-generation endpoint in this workflow. Free GitHub CPU and public discovery tools can support continuous research and deterministic checks, but they do not create unlimited AI analysis. Broad search does not grant access to restricted sources or permission to reuse copyrighted material.

## Current operating interpretation

This is now a broader research, audit, candidate-management and safe-repair foundation—not a fully autonomous senior engineering team and not a guarantee of top-tier documentary output. The next engineering milestones are: latest CI pass; claim-level research dossiers with source verification; artifact-based per-stage QC; reproducible technique benchmarks; detailed test-failure diagnostics; and guarded candidate patches that run on isolated branches with full regression evidence.

## Quality and safety boundary

The research scope is broad across legitimate public sources and methods. It does not bypass access controls, platform terms, copyright/licensing, privacy, law, security controls, or explicit spending approval. Newly discovered software, models and assets are not installed or used in production without verification and evaluation.
