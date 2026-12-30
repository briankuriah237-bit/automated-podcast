# OpenAI Studio Intelligence and Autonomous Engineering

Updated: 2026-12-29

## Purpose

The former daily local three-GGUF learning brain has been replaced on the continuous research/audit/learning path by OpenAI reasoning models. The daily workflow now combines public-source research, studio package/code audits, competitor metadata observations, whole-pipeline assessment, persistent learning reports, and a separate autonomous code-repair workflow.

## Model roles

- **GPT-6.2 Sol** is the default daily model for web research, research strategy, production/creative review, patch proposals and ordinary engineering review.
- **GPT-6.3 Astra** is reserved for higher-effort critic and engineering-review roles. It is not selected unless the operator explicitly enables the deep-model approval input.
- The Responses API is used for structured JSON output. No local GGUF model is downloaded by either the daily learning workflow or the autonomous engineer workflow.

## Daily research and learning

`.github/workflows/competitor-watch.yml` runs daily at 04:23 UTC (07:23 Kenya time). It:

1. Runs public discovery across all twelve documentary-production areas through the OpenAI research adapter.
2. Audits the studio archive/codebase and tracks public competitor video metadata.
3. Runs separate OpenAI strategist, creative-director and critic passes.
4. Stores the normalized assessment and priorities at `reports/ai-brain/daily_brain_report.json`.
5. Preserves the research/learning reports and reusable response caches.

OpenAI web research is automatic by default on scheduled intelligence runs and documentary-project runs once OPENAI_API_KEY is configured. The standard discovery model is GPT-6.2 Sol. Manual dispatch can turn web research off for that run. Research is capped at five web-search tool calls per request, an estimated USD 0.09 request budget and USD 0.15 research allocation per process. These are preflight estimates, not a guaranteed invoice ceiling. Deep research uses GPT-6.3 Astra only with separate approval.

## Repository access and fixes

`.github/workflows/ai-self-improvement.yml` runs daily at 06:17 UTC (09:17 Kenya time), and can also be dispatched manually. It checks out the full repository and gives the OpenAI engineer a tracked-file inventory plus relevant code, tests and documentation context.

The agent may propose writes to supported project source, test, documentation and web-asset text files. It must add a regression test and pass compilation, the complete Python test suite, static security checks and two separate engineering reviews before its patch is committed and pushed.

The agent can read the full checked-out repository locally; the model prompt is deliberately bounded and includes a repository-wide file inventory and focused excerpts rather than uploading every file blindly on every request.

### Protected files and controls

The agent cannot modify:
- GitHub workflow definitions, GitHub Actions definitions or repository permission settings.
- Secrets, environment files, credentials, token/private-key files.
- The OpenAI model adapter, research adapter, old local-model adapter or the self-improvement agent/guard itself.
- Dependency manifests and lockfiles.
- Binary assets or unsupported file formats.

Additional patch checks reject risky references to budget, rights, publishing, authorization and secret-handling controls. Existing test lines cannot be removed or rewritten. Patches are limited to 15 files and 800 changed lines. Any patch-application, compilation, test, static-security or review failure causes rollback to the baseline commit. Only the changed files in the validated patch are staged.

## Cost controls

OpenAI API billing is separate from a ChatGPT subscription.

- Daily standard reasoning uses GPT-6.2 Sol.
- Standard brain-learning workflow limit: four calls, $0.05 estimated request ceiling and $0.10 estimated process ceiling.
- Standard self-improvement workflow uses the same caps.
- Manual GPT-6.3 Astra approval raises the workflow ceiling to $0.25 per request and $0.30 per process.
- Successful model responses are cached for reuse. Cache hits do not make another API request.
- Preflight amounts are estimates, not an exact invoice guarantee. An OpenAI Platform project-level spend limit remains the authoritative account control.
- Research web-search calls require a separate explicit manual approval and retain their own per-request/process caps.

The workflows need the `OPENAI_API_KEY` repository secret. Without it, the model adapter blocks without making a request. No key is stored in source code.

## What video learning currently means

The daily collector still reads public YouTube search metadata. The owner-submitted Research Inbox remains optional additional learning, not a prerequisite or the source of the studio's normal research. It adds a separate, bounded review path: up to eight public channel/video entries, English captions where available for up to five, public article/PDF text and up to six public YouTube thumbnail images analysed by OpenAI vision. It does **not** download competitor video/audio streams, inspect every video frame or claim full-channel coverage. X/Twitter may block anonymous collection; a public excerpt can be supplied in the form. It has no access to private channel impressions, CTR, audience retention, watch time or demographics. The assessment must not claim those inputs were measured.

### Private Cloudflare R2 resource library

The autonomous documentary project now has a separate Cloudflare R2 intake path. At the beginning of each project run, it scans the shared resource prefix and the matching project-specific prefix, extracts bounded text from documents, resizes still images and uses FFmpeg/FFprobe to create timestamped sample frames from stored videos. Still images and video contact sheets are grouped into up to six labelled 2×2 visual overviews, covering up to 24 visual resources per review. OpenAI first assesses whether each uploaded item adds evidence, context or useful visual material. Irrelevant, duplicate or weak items are excluded with reasons. Selected resources become supplementary context for the story/visual plan; they are not treated as verified facts or licensed assets.

Independent online research ALWAYS runs after the library assessment, even when R2 contains useful material. OpenAI searches for primary documents, independent corroboration, counter-evidence and visual coverage gaps. User-provided resources never replace the studio's own source discovery or claim verification.

A raw video link is not a video stream. The normal text/reasoning model does not receive all frames or audio merely because a URL is in the prompt. For videos stored in R2, FFmpeg extracts a contact sheet of up to six representative timestamped frames. Audio is transcribed separately with gpt-transcribe only when the operator explicitly approves transcription for that workflow run (the default is OFF). Transcription is capped at 30 minutes and an estimated USD 0.15 per project run. This is sampled review—not continuous playback or full frame-by-frame inspection. The original video remains in the private bucket.

The R2 workflow accepts PDF, common text formats, still images, common video formats and audio files. PDF extraction uses selectable text from up to 20 pages; scanned documents without a text layer are not OCR-processed. Defaults are 24 objects, 512 MB per object and 1.5 GB total downloaded bytes per project run. The workflow uses read-only R2 credentials scoped to the resource bucket. It does not overwrite, move or delete original objects.

Original files remain in R2. Extracted document text, transcripts and inline image data are used only within the short-lived project run and are excluded from the public dossier, public action logs and persistent GitHub Actions caches. The dossier contains metadata-only resource inventory and sanitized relevance decisions. R2 configuration and limits are documented in [Cloudflare R2 Resource Library](CLOUDFLARE_RESOURCE_LIBRARY.md).

Public news/search sources and owner uploads are leads, not automatically verified facts. Material claims still require the separate source-retrieval, provenance, date, primary-record and corroboration process. Discovered tools, software, datasets and creative assets are not automatically installed or licensed.


## Owner-submitted Research Inbox and project prompts

The public issue form at .github/ISSUE_TEMPLATE/research-submission.yml accepts public channel/video/article/X/tutorial URLs and short public notes. The issue-triggered workflow processes owner-submitted issues only. Because the repository is public, private or confidential material must not be submitted.

The extractor is tools/research_inbox.py. It stores source metadata and hashes, but not full article text or raw video transcripts. OpenAI GPT-6.2 Sol assesses the niche, audience promise, topic selection, storytelling, retention, visual language and title/thumbnail principles. Public YouTube thumbnail references are passed as low-detail image inputs. A derived competitor profile and candidate technique playbook are stored under research/library/. Suggested code/workflow changes go through the guarded self-improvement agent; they are not accepted merely because a model recommended them.

For film-specific instructions, use projects/<project-id>/manifest.json. The creative_brief, competitor_reference_urls, competitor_profile_path, thumbnail_brief and visual_style_preferences fields are passed into the research/story/script/visual/sound/thumbnail planning stages. The thumbnail director creates three original design concepts and a recommended generation prompt.

Actual thumbnail image generation is a separate opt-in using the OpenAI Images API. It is limited to one low-quality 16:9 image per manually dispatched project run, with a configured USD 0.05 budget target (not a hard billing cap; actual API charges depend on usage). It is disabled by default. The generated image and usage report are added to the Runpod-ready handoff.

Each project performs independent online evidence discovery even when source_urls is empty. Optional source_urls and visual_reference_urls are assessed for relevance by OpenAI; irrelevant or inaccessible references are excluded rather than automatically trusted. After the visual plan is created, a second bounded online search creates reports/projects/<project-id>/visual_asset_discovery.json with image/footage archive and collection-page candidates, scene relevance and rights checks. These are source-page leads only: the workflow does not claim to have downloaded, licensed or cleared the underlying media.

### Copyrighted images and video: fair-use assessment

The studio must not automatically reject relevant photographs, images or video clips merely because they are copyrighted or lack a general reuse licence. It should search for and evaluate copyrighted material alongside licensed and public-domain sources. Where a licence or permission covers the intended use, follow its exact terms. Otherwise, assess the specific proposed use under the US fair-use framework, applying all four factors to the actual scene and excerpt. Documentary criticism, commentary, analysis and news reporting can support fair use, but no category of documentary use is automatically fair. Monetization is part of the purpose-and-character analysis, not an automatic bar.

Prefer transformative uses in which narration, criticism, analysis, annotation or context directly engages with the selected material. Use only the portion reasonably needed; do not use a copyrighted image or clip as generic decoration or a substitute for the original. There is no fixed safe duration or percentage. Record the source, creator, intended editorial purpose, amount/duration, commentary, four-factor reasoning, credit details, licence status and risk/decision in the rights register. Attribution alone does not establish permission or fair use. AI can identify and document a fair-use candidate, but must not promise legal clearance; high-risk or uncertain cases require qualified review or permission, otherwise use an alternative. See the [US Copyright Office Fair Use Index](https://copyright.gov/fair-use/) and [17 U.S.C. § 107](https://www.copyright.gov/title17/92chap1.html). The current project workflow creates research/script/verification/production artifacts and a checksummed Runpod-ready ZIP. It does not yet dispatch a GPU render job to Runpod or create the final MP4. That dispatch remains a separate integration and requires funded-account acceptance testing. No Runpod resource is created by this workflow.

## Deployment state and limits

This is an OpenAI-led research, audit, learning and guarded repository-fix system. A successful GitHub code commit does not by itself deploy code into a funded Runpod workstation, render a finished documentary, upload a video or prove YouTube audience performance. Those are separate production and publishing integrations. Runpod resources are not started or billed by these daily workflows.
