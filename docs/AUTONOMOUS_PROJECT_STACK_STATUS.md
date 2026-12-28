# Autonomous Documentary Brain — Implementation Status

Updated: 2026-12-28  
Repository: https://github.com/briankuriah237-bit/automated-podcast

## Implemented in GitHub

1. **Free three-model brain** — Qwen2.5-7B, Qwen2.5-14B and DeepSeek-R1-Distill-Qwen-7B, all pinned Q4_K_M GGUF weights, routed to specialist roles in `tools/free_model_brain.py`. Models load sequentially on a free CPU runner; no Runpod API or paid inference is used by the default project/self-improvement code.
2. **Investigative source retrieval** — bounded public HTTP(S)/PDF extraction with URL/SSRF checks, source IDs, dates, publisher and content hashes.
3. **Claim-to-evidence verification** — DeepSeek receives two claims per batch and up to three relevant source candidates per claim. It can only cite supplied source IDs. Quotes must match retrieved text exactly and be 25 words or shorter. High-risk allegations require a primary/official candidate and more than one publisher host. If the model is unavailable, the claim review status is unavailable and no verdicts are emitted.
4. **Autonomous project creation** — Qwen 7B creates targeted research plans; public search discovers source leads; Qwen 14B generates a story blueprint and drafts script sections; Qwen 14B creates visual and sound plans; missing plans for an existing script can also be generated automatically.
5. **Stage reviews** — story, script, visual and sound artifacts are reviewed section by section. Incomplete review is a blocker.
6. **Final output QC** — ffprobe/ffmpeg runtime, resolution, frame rate, stream-duration, black/frozen frame, silence, loudness, true peak and subtitle checks. Rights ledger and factual evidence are mandatory for release.
7. **Learning and self-improvement** — project-level repair plans include acceptance tests and rollback. The weekly guarded engineer proposes small code patches, runs all tests and a static security scan, then requires independent DeepSeek and Qwen 14B approvals before a commit.
8. **Automation workflows** — separate fast regression checks, manual model smoke test, manifest-triggered project workflow and weekly self-improvement workflow.

## Latest automated validation

The fast engine regression run for commit `c357fabb13aa6b0e67a9f18d28e820bc822689a0` succeeded:

- Python compilation: passed.
- Full repository root Python test suite: **79 passed**.
- `git diff --check`: passed.

This validates local logic and mocked API/model paths; it does not prove that the real GGUF models have been downloaded or loaded.

The full v9.8.0 studio ZIP had previously passed its separate package validation: 248 tests, plus 24 subtests. This is separate from the new cloud brain code.

## Not yet proven / not yet connected

- Live Qwen7/Qwen14/DeepSeek download and llama.cpp CPU inference benchmark.
- Complete project run using all three actual models and actual research URLs.
- Full final video rendering on a funded Runpod GPU with measured quality output.
- Secure YouTube upload/publishing adapter and private channel analytics connection.
- Restore drills and backup persistence for a finished project bundle across the GitHub workflow and Runpod production stages.

The model benchmark workflow and project workflow are committed and ready for dispatch. No Runpod Pod or Serverless endpoint has been created. The last account check returned a zero Runpod balance and no active Pods/endpoints.

## Operating interpretation

This is now an autonomous research/script/production-plan/evidence/QC orchestration foundation, not a proven “Hollywood output” factory yet. A full film cannot be called publishable until the real model run, rights register, source claims and final rendered export all pass their measured gates. The YouTube publishing and Runpod production adapters remain future integration work. Do not mark the whole studio complete based only on the green unit-test suite.
