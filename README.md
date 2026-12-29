# US Investigative Documentary Studio

**Code home:** https://github.com/briankuriah237-bit/automated-podcast

This repository is the permanent code home and automation control plane for the US Investigative Documentary Studio. It is not a hosted website. GitHub Actions orchestrates the pipeline and runs package audits and the local three-model brain. **OpenAI Responses API web search is now the documentary research provider** for capability research, topic discovery and project source discovery. Runpod is reserved for separately approved GPU production.

## Continuous research, audit and learning

The **Continuous Documentary Research, Audit and Learning** workflow runs daily at 04:23 UTC (07:23 East Africa Time), and can be started manually from GitHub Actions.

The research/audit engine is version 3.0.0 at `tools/continuous_improvement_engine.py`; web research is provided by `tools/openai_research_engine.py`. See the [v2 implementation status and remaining gaps](docs/ENGINE_V2_IMPLEMENTATION_STATUS.md) for the current evidence and validation state. Its remit is intentionally broad across the entire documentary production chain:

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

It uses OpenAI's Responses API with the required `web_search` tool to find documentary research evidence and production techniques. Only URLs returned in the API's web-search source list are accepted as research leads. It deduplicates and scores these leads, samples public YouTube metadata without downloading media, compares repeated public-count observations, audits the studio ZIP inventory and stage capability indicators, and writes a prioritized improvement backlog. Static capability matches are explicitly not treated as functional proof.

Reports are committed to `reports/continuous-improvement/`. They include public research leads, competitor snapshots, package inventory/audit, run diagnostics, and improvement priorities. A zero-result competitor collection is now explicitly marked as failed/degraded; it is not interpreted as evidence that no competitors exist.

## Free three-model AI brain

The local studio brain still uses three pinned GGUF models through llama.cpp: **Qwen2.5-7B** (structured planning and systems analysis), **Qwen2.5-14B** (creative direction and script/visual/audio reviews), and **DeepSeek-R1-Distill-Qwen-7B** (skeptical technical and evidence review). They load one at a time on a free public GitHub-hosted CPU runner. **OpenAI models now perform external web research**: GPT-6 Luna handles the majority of standard discovery. GPT-6.3 Astra is blocked unless separately approved for a deep investigation. The local three-model brain remains responsible for creative reviews, workflow reasoning and independent critique. DeepSeek makes the first claim assessment and Qwen 7B independently challenges it; disagreements block the claim.

The autonomous topic scout runs weekly, researches candidate US investigative stories and only selects a project when source diversity, an official-record lead, originality and evidence-feasibility thresholds pass. It creates a project manifest and starts the autonomous project workflow. That project brain gathers public source leads, drafts story/script/visual/audio candidates, checks claims against retrieved source text and performs final-output QC when a rendered video is supplied. The daily AI engineer reads the latest three-model assessment and its own persistent improvement history, proposes a small code improvement across research, source verification, orchestration, media QC, topic scouting or production handoff, adds a regression test, runs the full suite and static security checks, then requires independent DeepSeek and Qwen 14B approval before committing a patch. Rejections and test failures are recorded so the next cycle can avoid repeating the same failed proposal.

See [Free AI Brain deployment details](docs/FREE_AI_BRAIN.md) and [Autonomous stack implementation status](docs/AUTONOMOUS_PROJECT_STACK_STATUS.md).

**Start a documentary:** copy `projects/example/manifest.template.json` to `projects/<project-id>/manifest.json`, fill its title/topic and optional seed URLs, then commit it. The [Autonomous Documentary Project workflow](https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/autonomous-documentary-project.yml) starts automatically. You can also dispatch it manually with the manifest path.

**Measured local-model performance:** the latest pinned-model [Free AI Brain CPU benchmark](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639896) passed for all three models. Measured speeds on one public GitHub runner: Qwen 7B **0.637 tokens/sec**, Qwen 14B **0.337 tokens/sec**, DeepSeek 7B **4.341 tokens/sec**. They loaded sequentially and returned valid JSON; total smoke test time was **204.74 seconds**, with $0 local inference cost.

**Start an autonomous weekly story search:** the [Autonomous Weekly Documentary Topic Scout](https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/autonomous-topic-scout.yml) runs Monday at 07:50 Kenya time. It searches for source-rich stories and, if one passes the provisional quality checks, automatically starts a complete project research/script/evidence/production-planning run. It can also be started manually from the workflow page.

The current project pipeline creates a checksummed Runpod production handoff, but it does not yet launch Runpod GPU rendering or publish to YouTube. Those are the remaining production/publishing adapters to connect and verify. Runpod remains reserved for funded rendering, not AI inference.

## Top-tier stage standards

The measurable acceptance standard for every production stage is documented in [Stage Quality Gates](docs/STAGE_QUALITY_GATES.md). It covers evidence provenance, originality and audience demand, claim-linked scripting, asset rights, thumbnail accuracy, narration/subtitle quality, editing, sound, technical QC, compute safety, YouTube packaging, analytics and recovery. Missing measurements must remain "not measured"; quality gates cannot be averaged away by stronger scores in other stages.

## Autonomous implementation and repair policy

The engine has a strict repair boundary:

- The daily AI engineer can implement small code repairs and capabilities in the allowlisted research engine, source verifier, documentary orchestrator, output QC, topic scout, production handoff and their tests.
- Each behaviour change must include a new regression test, compile successfully, pass the complete test suite, pass a static security scan and receive two independent model approvals. Failed candidates are rolled back.
- The engineer reads the latest daily Qwen/DeepSeek stage audit and a persistent JSONL history of accepted/rejected attempts. It publishes its run report and learning history back to the repository after every run.
- The current automated code-patch scope is the repository control plane. It does not yet rewrite arbitrary files inside the versioned Runpod studio ZIP, change model configuration, dependencies, workflow permissions, credentials, budgets, rights/legal gates or publishing release gates. Those remain protected until a separately tested package-level repair mechanism exists.
- Discovered software, models, datasets, footage, music, fonts and other assets are never automatically installed or adopted. Their licences, security, terms, compatibility, quality and cost must be reviewed and benchmarked first.

This provides autonomous discovery and safe maintenance without allowing an unreviewed search result or agent suggestion to rewrite the production system.

## Compute, cost and access

GitHub-hosted CPU runners execute orchestration and the local three-model brain; those local model calls have no per-token API charge. OpenAI web research is a separate paid API service: the adapter defaults to GPT-6 Luna at **$0.10 per 1M input tokens and $0.50 per 1M output tokens**; the deep model requires explicit approval. Hosted web search is billed separately. Built-in web search costs **$10 per 1,000 search calls**, plus search-content tokens billed at the model rate. These rates are usage-based and can change. A new paid search is permitted only when `OPENAI_API_KEY`, `OPENAI_RESEARCH_ENABLED=true` and a manual workflow-dispatch approval are present. Deep-model use requires a second approval. Scheduled/push runs cannot authorize paid searches. Completed research is cached for 30 days and reused across runs; routine planning and synthesis remain with Qwen/DeepSeek. The adapter caps each response at two built-in tool calls, two API requests per process, a $0.03 estimated request ceiling and a $0.05 estimated process ceiling. These estimates do not replace the OpenAI Platform project-level spend limit. <https://platform.openai.com/pricing>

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
- Autonomous weekly topic scout: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/autonomous-topic-scout.yml
- Autonomous documentary project: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/autonomous-documentary-project.yml
- Free three-model CPU benchmark: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/free-model-brain-smoke.yml
- Daily three-model learning report: https://github.com/briankuriah237-bit/automated-podcast/tree/main/reports/ai-brain
- Daily guarded AI self-improvement: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/ai-self-improvement.yml
- Fast research-engine regression tests: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/engine-tests.yml
- Studio regression validation: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/documentary-studio.yml
- Read-only Runpod balance check: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/self-improvement-daemon.yml
- Daily continuous-improvement reports: https://github.com/briankuriah237-bit/automated-podcast/tree/main/reports/continuous-improvement
