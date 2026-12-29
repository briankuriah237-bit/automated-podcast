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

New OpenAI web-search calls remain opt-in on manual workflow dispatch. The approval defaults to false. The standard discovery model is GPT-6.2 Sol when search is approved; deep research uses GPT-6.3 Astra only with separate approval.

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

The daily collector currently reads public YouTube search metadata: title, channel, publication date, duration, public view/like/comment counts when exposed, URLs and repeated-snapshot view changes. It does **not** download competitor video/audio, transcribe full videos, inspect every frame or analyse complete scripts. It also does not have access to private channel impressions, CTR, audience retention, watch time or demographics. The OpenAI learning report must not claim those inputs were measured.

Public news/search sources are collected as leads, not verified facts. Material claims still require the separate source-retrieval, provenance, date, primary-record and corroboration process. Discovered tools, software, datasets and creative assets are not automatically installed or licensed.

## Deployment state and limits

This is an OpenAI-led research, audit, learning and guarded repository-fix system. A successful GitHub code commit does not by itself deploy code into a funded Runpod workstation, render a finished documentary, upload a video or prove YouTube audience performance. Those are separate production and publishing integrations. Runpod resources are not started or billed by these daily workflows.
