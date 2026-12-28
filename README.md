# US Investigative Documentary Studio

**Code home:** https://github.com/briankuriah237-bit/automated-podcast

This repository is the permanent code home and automation control plane for the US Investigative Documentary Studio. It is not a hosted website. GitHub-hosted CPU runners operate the free research, package audit and safe-maintenance loop. Runpod is reserved for separately approved GPU experiments; it is not required for ordinary research or source audits.

## Continuous research, audit and learning

The **Continuous Documentary Research, Audit and Learning** workflow runs daily at 04:23 UTC (07:23 East Africa Time), and can be started manually from GitHub Actions.

The engine is version 2.0.0 at `tools/continuous_improvement_engine.py`. See the [v2 implementation status and remaining gaps](docs/ENGINE_V2_IMPLEMENTATION_STATUS.md) for the current evidence and validation state. Its remit is intentionally broad across the entire documentary production chain:

- Investigative research, primary records, court filings, public archives, source verification and evidence provenance.
- Story originality, audience demand, competitive positioning and narrative structure.
- Scriptwriting, factual/legal review, pacing and retention.
- Archival visual discovery, image restoration, evidence graphics and visual storytelling.
- Thumbnail/title packaging and experiment research.
- Narration, speech alignment, transcription and subtitles.
- Professional editing, compositing, motion graphics, color and sound design.
- Loudness, sync, black-frame, freeze-frame, silence and technical QC.
- YouTube publishing, accessibility, metadata, policy and monetization.
- Analytics, retention learning, backups, reproducibility, security and incident recovery.

It searches public web and news indexes, samples public YouTube metadata without downloading media, deduplicates source URLs, scores leads with explainable heuristic components, captures per-query failures, compares repeated public-count observations, audits the studio ZIP inventory and stage capability indicators, and writes a prioritized improvement backlog. Static capability matches are explicitly not treated as functional proof.

Reports are committed to `reports/continuous-improvement/`. They include public research leads, competitor snapshots, package inventory/audit, run diagnostics, and improvement priorities. A zero-result competitor collection is now explicitly marked as failed/degraded; it is not interpreted as evidence that no competitors exist.

## Top-tier stage standards

The measurable acceptance standard for every production stage is documented in [Stage Quality Gates](docs/STAGE_QUALITY_GATES.md). It covers evidence provenance, originality and audience demand, claim-linked scripting, asset rights, thumbnail accuracy, narration/subtitle quality, editing, sound, technical QC, compute safety, YouTube packaging, analytics and recovery. Missing measurements must remain "not measured"; quality gates cannot be averaged away by stronger scores in other stages.

## Repairs and improvement policy

The engine has a strict repair boundary:

- It may automatically make only deterministic, allowlisted maintenance repairs that do not alter production behaviour. The current allowlist corrects a stale release-tag expectation inside package test files when it conflicts with the version in the ZIP filename.
- The package workflow first checks the archive, applies the test-only correction, extracts it with path-traversal and symlink checks, compiles the Python source, and runs the full regression suite plus JSON and shell validation.
- The repaired ZIP is committed only after validation succeeds.
- Other defects become prioritized findings and repair proposals. Production logic, editorial decisions, factual claims, source rights, credentials, security controls and publishing behaviour are not autonomously rewritten or bypassed.
- Discovered software, models, datasets, footage, music, fonts and other assets are never automatically installed or adopted. Their licences, security, terms, compatibility, quality and cost must be reviewed and benchmarked first.

This provides autonomous discovery and safe maintenance without allowing an unreviewed search result or agent suggestion to rewrite the production system.

## Compute, cost and access

The daily loop is CPU-only and does not need TinyFish, Runpod or a paid GPU. Standard GitHub-hosted runner availability and public search/YouTube rate limits still apply. No system can honestly promise unlimited processing, unlimited free search, or unrestricted model reasoning. The engine does not call a paid LLM API or launch GPU resources.

The **GPU Research — Read-only Balance Check** workflow is manual only. If the optional `RUNPOD_API_KEY` secret is configured, it can read the Runpod prepaid balance. It cannot create Pods, endpoints, volumes or any other billable resource. A balance increase alone never starts a paid workload. No Runpod resource may be created without separate explicit approval.

## Important interpretation

- Search rankings are discovery priorities, not verified facts, truth scores or endorsements.
- Public competitor metrics are incomplete. Views/day is a rough estimate; only repeated snapshots provide observed changes. Public data cannot reveal private impressions, click-through rate, watch-time retention or audience demographics.
- Competitor titles, thumbnails, footage, narration, scripts and distinctive creative work must not be copied.
- Research output is not ready for documentary scripting until claims are checked against primary sources, dates, independent corroboration and contradictions.
- An audit pass is not a guarantee of a top-tier film. Quality still requires stage-specific benchmarks and human editorial, legal and rights sign-off.

## Useful links

- Repository: https://github.com/briankuriah237-bit/automated-podcast
- Actions: https://github.com/briankuriah237-bit/automated-podcast/actions
- Continuous research and audit: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/competitor-watch.yml
- Fast research-engine regression tests: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/engine-tests.yml
- Studio regression validation: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/documentary-studio.yml
- Read-only Runpod balance check: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/self-improvement-daemon.yml
- Daily continuous-improvement reports: https://github.com/briankuriah237-bit/automated-podcast/tree/main/reports/continuous-improvement
