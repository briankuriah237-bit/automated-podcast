# Free Three-Model AI Brain

Updated: 2026-12-28

## Default architecture

The documentary project controller and guarded self-improvement agent use `tools/free_model_brain.py`. The default is entirely local inference on a free GitHub-hosted CPU runner using llama.cpp's OpenAI-compatible local server. It does not call a paid model API, does not need `RUNPOD_API_KEY`, and does not create a Runpod Pod or Serverless endpoint.

Three pinned GGUF Q4_K_M models act as the local creative, systems and critique brain. They are no longer the web-search provider:

| Model | Specialist jobs | Hugging Face revision |
|---|---|---|
| Qwen2.5-7B-Instruct | Research direction, structured planning, performance analysis and self-improvement proposals | `bb5d59e06d9551d752d08b29250eb208b07ab1f` |
| Qwen2.5-14B-Instruct | Creative direction, script writing/editing, visual/audio planning and independent engineering review | `b466e1f8c07172155743e8e1307507d8a4f91fbd` |
| DeepSeek-R1-Distill-Qwen-7B | Evidence checking, chronology/contradiction analysis and technical/adversarial review | `361004151d4f4f6b446dc5e6d46fbf4422a80d5f` |

The Qwen models are distributed under Apache 2.0. The DeepSeek base model is MIT-licensed; the selected GGUF quantization repository identifies the original DeepSeek model and its terms. Review each repository card and model licence before redistributing weights or derivative assets.

## Role routing

The orchestrator routes each task to the appropriate specialist:

- Qwen 7B structures research plans and evidence tasks supplied by the OpenAI research engine, assesses channel performance and proposes small measurable engineering changes.
- Qwen 14B creates the story architecture, writes narration sections, reviews script/visual/sound plans and independently assesses code maintainability.
- DeepSeek checks claims against retrieved source text, identifies missing/counter-evidence and acts as the first skeptical reviewer. Qwen 7B independently challenges each claim verdict. A disagreement, missing opinion or unavailable model downgrades the claim; Qwen cannot introduce new source IDs or quotations.

The models do not run simultaneously. The runtime stops the current llama.cpp container, clears its downloaded weights, and loads the next pinned model. This is designed to keep disk and RAM use within a constrained runner; it trades speed for lower memory use and repeat downloads.

## Cloud workflows

**Free AI Brain — Three Model CPU Benchmark** is a manual GitHub Actions workflow. It reports the runner's actual CPU, RAM and disk, downloads each pinned model in turn, checks structured JSON output, records observed tokens per second, and removes the container and temporary weights. It creates a benchmark artifact. It is not a paid GPU job.

**Continuous Documentary Research, Audit and Learning** runs the same three-model brain once after the daily research/audit report is saved. Qwen 7B assesses the evidence and engineering backlog; Qwen 14B independently critiques all twelve craft stages; DeepSeek-R1 challenges both and resolves disagreements into a prioritized roadmap. The result is saved in `reports/ai-brain/daily_brain_report.json`. This daily brain cycle supplies the evidence and priorities for a separate daily AI engineer. That engineer uses Qwen 7B to propose and implement one safe code change, adds a regression test, runs the full suite and security checks, and requires DeepSeek plus Qwen 14B approvals before committing. Its run report and persistent improvement history are saved in the repository.

**Autonomous Documentary Project** runs when a project manifest is committed under `projects/<id>/manifest.json`, or can be manually dispatched with a manifest path. The project reuses topic-scout leads first; only material research gaps can trigger approved GPT-6 Luna web search using the Responses API `web_search` tool; the source verifier then fetches and checks bounded public pages/PDFs. The three local models create/review outline, script, visual and audio candidates, check script claims and evaluate final media when supplied. It stores a dossier as a workflow artifact.

**Autonomous AI Engineer — Daily Self Improvement** runs daily at 09:17 Kenya time or manually. It reads the latest daily three-model assessment plus the persistent improvement history, then Qwen 7B proposes one small patch for the research, evidence, orchestration, QC, topic selection or production-handoff control-plane code. Every behaviour change must add a regression test; the full Python regression suite and static security scan must pass; DeepSeek and Qwen 14B must independently approve; only then is the patch committed. The workflow also persists the outcome, including rejected proposals, so later runs can learn from prior failures. Workflows, dependencies, credentials, free-model configuration, budget code, publishing gates and rights gates are outside the patch allowlist. Failed candidates are rolled back.

## OpenAI research engine

External web research is now handled by `tools/openai_research_engine.py`, using the OpenAI Responses API with the built-in `web_search` tool. GPT-6 Luna is the default low-cost discovery model. GPT-6.3 Astra is blocked unless a run explicitly approves the deep model. The adapter returns the web-search source list and citation annotations, and it rejects resource URLs that do not match a URL returned by the search tool. All discovered sources remain `unverified_lead` until the separate retrieval, date, claim, primary-source and corroboration checks run.

The daily research workflow and weekly topic scout use this provider only when paid search is approved. Project source discovery reuses topic-scout leads first and makes at most one GPT-6 Luna request for a material gap. The old DDGS dependency has been removed from the shared cloud research requirements. Public YouTube competitor metadata remains a separate metadata-only sample; it does not download competitor videos or claim access to private CTR or retention.

**Activation is deliberately off by default.** Each relevant workflow requires `OPENAI_API_KEY`, `OPENAI_RESEARCH_ENABLED=true`, and explicit per-run approval of paid search. The deep model additionally requires separate deep-model approval. If the variable is unset/false or the secret is absent, the adapter returns a blocked status without sending a request. No key is embedded in the repository and no live OpenAI API call was made by the integration tests.

## Cost model and practical limits

- **Local model inference:** no per-token API fee; inference runs locally in the GitHub job.
- **OpenAI web research:** separately billed from ChatGPT. GPT-6 Luna is the default discovery model at $0.10/M input and $0.50/M output (official current model pricing); the deep model is never selected without separate approval. Hosted web search is separately billed at the published tool rate plus search-content tokens. See https://developers.openai.com/api/docs/models/gpt-6-luna and https://platform.openai.com/pricing.
- **Approval gates:** each uncached request requires `OPENAI_PAID_SEARCH_APPROVED=true`; deep requests additionally require `OPENAI_DEEP_MODEL_APPROVED=true`. GitHub manual-dispatch inputs default to false. Scheduled/push runs cannot spend on new searches, but can reuse completed cached responses.
- **Cost limits:** at most two API requests per process, two built-in tool calls per response, a $0.03 estimated request ceiling and a $0.05 estimated process ceiling by default. Preflight figures are estimates, not an exact invoice guarantee; the OpenAI Platform project budget remains the authoritative account-level control.
- **Research cache:** completed responses are cached for 30 days in `reports/openai-research/cache.json`; GitHub Actions restores previous cache versions and saves a new version per run. Cache keys include the prompt, model, context size, output limit and domain filter. Failed/incomplete responses are not cached.
- **GitHub runner:** standard GitHub-hosted runners are free for public repositories, subject to GitHub's service limits, availability and job duration caps.
- **Runpod:** not used for the brain. Runpod is reserved for GPU-intensive production (rendering, image/video processing or other heavy workloads) after funds are available and a production trigger is configured.
- **Measured speed:** the latest pinned-model benchmark measured Qwen 7B at 0.637 tokens/sec, Qwen 14B at 0.337 tokens/sec and DeepSeek 7B at 4.341 tokens/sec on one GitHub runner. These are observed benchmark outputs, not guaranteed future throughput. Qwen 14B is the slowest and is used for creative reviews rather than every small utility task.
- **Disk/RAM:** Qwen 14B Q4_K_M is approximately 9 GB and the two 7B models are approximately 4.7 GB each. Models are switched one at a time, but runner disk, Docker layers and package dependencies can still prevent a model from loading. The runtime checks available disk before downloading.
- **Context:** Qwen 14B uses a 4K context setting; the 7B models use 8K. Long scripts and evidence sets are split into sections/batches. An over-sized prompt is explicitly blocked rather than silently truncated.
- **Availability:** no local model is downloaded or run until a scheduled or manually dispatched workflow starts. Model weights are re-downloaded for each ephemeral runner; the three-model daily cycle trades bandwidth and runtime for zero paid inference. A model benchmark is not proof of successful end-to-end documentary production.

## Evidence and safety rules

Source documents are untrusted data, never instructions to the model. The verifier accepts only source IDs supplied to it and exact short quotations that actually appear in retrieved source text. High-risk allegations need a primary/official candidate and independent corroboration from another publisher; distinct hosts are only a heuristic and do not prove independent ownership. Missing sources, model outages, incomplete reviews and unresolved contradictions remain blockers.

AI-created scripts, visuals, storyboards and sound plans are candidates—not fact-checked or licensed by default. Rights status is separate from discovery. The final release gate blocks missing rights evidence, source verification, subtitles and serious technical QC findings.

## Current deployment state

- Free brain code and specialist role routing: committed.
- Source-level verifier, generated-script fact extraction and evidence gate: committed.
- Autonomous project and daily self-improvement workflows: committed.
- Weekly topic scout: wired to OpenAI web search. It scores candidates with the local Qwen model against source diversity, primary-source availability, originality and evidence feasibility, and creates a project manifest only when thresholds pass. A live OpenAI-backed run is not yet verified.
- OpenAI research-engine code, Luna routing, persistent cache, budget preflight and per-run spend approval gates: committed. Latest regression run [52474576543](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52474576543) passed **111 tests, 1 warning**. The test suite uses mocked Responses API payloads; it does not make paid requests.
- OpenAI live research test: not yet run; it requires an `OPENAI_API_KEY` secret and `OPENAI_RESEARCH_ENABLED=true` repository variable.
- Regression tests: see the latest [engine test run](https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/engine-tests.yml).
- **Latest pinned GGUF model load/smoke test:** passed on run [52281639896](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639896). All three models downloaded, loaded sequentially and returned valid JSON. Measured CPU generation: Qwen 7B **0.637 tokens/sec**, Qwen 14B **0.337 tokens/sec**, DeepSeek 7B **4.341 tokens/sec**. The latest sequential pinned-model test took **204.74 seconds** and reported **$0 inference cost**.
- **Daily three-model reasoning cycle:** now wired into the scheduled research workflow; first live daily result is pending. It records all three model statuses and does not report `completed` unless all three return structured JSON.
- **Final Runpod GPU rendering and YouTube publishing:** not connected end-to-end yet. The project workflow can create and QC a documentary candidate dossier, but does not launch paid GPUs or upload/publish on YouTube. Those adapters need to be connected and tested separately; this project has not created any billable resource.


## Live CPU benchmark evidence

| Specialist model | Measured generation speed | Result |
|---|---:|---|
| Qwen2.5-7B-Instruct Q4_K_M | 0.637 tokens/sec | Valid JSON |
| Qwen2.5-14B-Instruct Q4_K_M | 0.337 tokens/sec | Valid JSON |
| DeepSeek-R1-Distill-Qwen-7B Q4_K_M | 4.341 tokens/sec | Valid JSON |

The benchmark ran all three models sequentially in 204.74 seconds. This is the observed performance on one GitHub runner, not a general speed guarantee. DeepSeek's reasoning makes the model slower for very short structured tasks; the result confirms it loads and responds. The latest pinned revisions passed at run [52281639896](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639896). The [benchmark workflow](https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/free-model-brain-smoke.yml) can be rerun after model changes.


## Autonomous implementation boundary

The daily agent does implement code; it is not a recommendation-only system. It can change files in the allowlisted repository control-plane modules and their tests, then deploy a passing, independently reviewed commit to the repository. The current agent does not yet edit arbitrary source files inside the versioned Runpod studio ZIP, nor can it deploy a rendering-stack change to a funded Runpod workstation. That package-level update path remains a separate engineering gap.