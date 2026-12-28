# Free Research Engine Audit — 2026-12-28

## Executive rating

**Overall: 5.5/10 — useful free discovery prototype, not yet a dependable research or self-improvement engine.**

This audit covers the GitHub-committed free research engine at `tools/free_research_watch.py`, its three unit tests, the dependency file, the daily workflow, and the first committed research snapshot. It does not claim to be a complete source-code audit of every module inside the v9.8.0 ZIP.

## What is working

- Runs on GitHub-hosted CPU runners; it does not need Runpod or paid GPU hours.
- Covers 11 declared production areas: research strategy, story scoring, thumbnail strategy and production, scripting/retention, editing, narration/subtitles, technical QC, upload, monetization/analytics, and recovery/security.
- Searches public web/news/video indexes through DDGS.
- Collects public YouTube metadata through yt-dlp without downloading video or audio.
- Labels resource leads as unverified, keeps rights status unknown, and marks implementation as not approved.
- Stores JSON snapshots and a Markdown digest in the repository.
- Includes a small test suite for HTTPS filtering, unverified labels, public video metadata, and snapshot deltas.
- The workflow runs compile checks and pytest before research, and commits changed reports.

## First live run evidence

The committed report generated at 2026-12-28 09:00 UTC shows:
- 11 research areas listed.
- 56 public resource records.
- 12 search errors.
- 22 text, 4 news, and 1 video search calls.
- **0 competitor videos collected** and 0 video errors reported.
- No Runpod resources requested.

This means the resource-discovery part produced output, but competitor intelligence did not yet deliver a usable sample. The 12 search errors are not broken down sufficiently in the digest to diagnose provider/channel failure.

## Scorecard

| Area | Score | Assessment |
|---|---:|---|
| Cost control / zero-GPU operation | 9/10 | CPU-only workflow; no paid compute path in this script. |
| Breadth of discovery | 7/10 | 11 areas and multiple queries, but shallow query coverage. |
| Source quality / provenance | 5/10 | Domain-based authority hints are useful filters, not source verification. |
| Relevance and ranking | 3/10 | Relevance is keyword overlap against area labels, not semantic relevance or evidence quality. |
| Competitor intelligence | 2/10 | First run returned zero videos; public counts alone cannot reveal CTR or retention. |
| Historical trend analysis | 4/10 | Snapshot deltas exist, but only for repeat IDs and view counts; no robust cohort or trend analysis. |
| Reliability / observability | 4/10 | Errors are caught, but limited retry/backoff, provider diagnostics, and success thresholds. |
| Tests / regression coverage | 3/10 | Three narrow tests; no provider contract, failure-mode, rate-limit, data-quality, or end-to-end tests. |
| Security / rights guardrails | 8/10 | Does not execute third-party code or download media; unknown rights are explicitly flagged. |
| Actual self-improvement | 2/10 | It discovers resources; it does not validate improvements, test alternatives, update code, or learn from production outcomes. |

## Important technical limitations

1. **Authority scores are heuristics.** A domain receives a fixed trust hint based on its hostname. This does not verify the author, article, claim, date, or whether a page is official and current.
2. **Relevance scoring is weak.** It counts matches between a title/summary and words in the area label. It does not use the search query, entity matching, semantic similarity, source citations, or claim-level evidence.
3. **Search errors are opaque.** The digest gives only a total. The first run's 12 errors need provider, channel, query, HTTP/status, and retry context.
4. **Competitor sampling is not operationally proven.** The first report contains zero videos, so no competitor conclusions should be drawn. The zero error count does not prove successful retrieval.
5. **Views/day is a rough age-normalized estimate.** It is not growth velocity measured from repeated observations, watch time, retention, or satisfaction. Upload-date parsing and missing counts can bias it.
6. **Engagement rate is incomplete.** If one of likes/comments is missing, the code treats the missing value as zero; the resulting ratio may understate engagement.
7. **Snapshot history is thin.** It compares the current report with the immediately previous JSON file. A durable time-series dataset, retention policy, source identity and anomaly handling are not implemented.
8. **No editorial research synthesis.** It does not build a fact-checked source dossier, identify conflicting claims, trace primary documents, create story candidates, score originality/demand, or produce a research brief.
9. **No automatic improvement loop.** There is no evidence that it tests new tools, checks licences and compatibility, benchmarks candidate workflows, creates a change proposal, or measures whether a change improves documentary quality.
10. **Provider and platform constraints remain.** DDGS and yt-dlp are third-party integrations that can be rate-limited or change behaviour. Public YouTube metadata is incomplete and is not a substitute for the channel's private YouTube Analytics.

## Separate v9.8.0 CI finding

The latest v9.8.0 validation run (run 7, commit `e19a778d01e3c20bfb85cb263eae9e72b05bdaab`) completed with **125 passed and 1 failed**. The failure was not FFmpeg installation: the test `test_github_workflow_is_in_recognised_root_location` expected the obsolete image tag `documentary-studio:v9.5.8`, while the workflow now uses `documentary-studio:v9.8.0`. The previous explanation attributing this failure to missing FFmpeg was incorrect; FFmpeg installation completed successfully in that run.

## Priority improvements

1. Make competitor collection fail visibly when it returns zero results, and add provider diagnostics, retry/backoff, and a minimum-success threshold.
2. Replace authority/relevance hints with explainable scoring using source type, primary-source status, publication date, query relevance, author/publisher identity, corroboration, and evidence quality. Keep all scores labelled provisional.
3. Add deduplication by canonical URL, normalized publisher identity, and story/entity; retain publication and observation timestamps.
4. Store append-only daily snapshots and compute repeat-observation velocity with interval and missing-data checks.
5. Add a research dossier stage: source list, claims, direct quotations kept short, primary-source links, contradictions, confidence, and unresolved questions.
6. Add a separate story opportunity score using originality, audience demand, competition, available evidence, rights feasibility, and production cost. Do not infer demand from view counts alone.
7. Add tests for provider failures, malformed responses, zero-result runs, rate limiting, retry behaviour, invalid URLs, missing metrics, timezone/date edge cases, duplicate sources, and end-to-end report generation.
8. Only after research quality is reliable, add a guarded improvement proposal process: candidate changes in branches, isolated tests, security/rights review, explicit approval for consequential changes, and measured before/after outcomes.

## Bottom line

Keep the free research workflow enabled: it is a useful low-cost discovery collector. Do **not** treat its current rankings as verified research, its competitor sample as representative, or the engine as autonomous self-improvement. The next milestone should be a reliable, auditable research-and-evidence pipeline—not more search volume.
