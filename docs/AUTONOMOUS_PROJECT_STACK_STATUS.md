# Autonomous Documentary Brain — Implementation Status

Updated: 2026-12-28  
Repository: https://github.com/briankuriah237-bit/automated-podcast

## Implemented in GitHub

1. **Free three-model brain** — Qwen2.5-7B, Qwen2.5-14B and DeepSeek-R1-Distill-Qwen-7B, all pinned Q4_K_M GGUF weights, routed to specialist roles in `tools/free_model_brain.py`. Models load sequentially on a free CPU runner; no Runpod API or paid inference is used by the default project/self-improvement code.
2. **Investigative source retrieval** — bounded public HTTP(S)/PDF extraction with URL/SSRF checks, source IDs, dates, publisher and content hashes.
3. **Claim-to-evidence verification** — DeepSeek receives two claims per batch and up to three relevant source candidates per claim. It can only cite supplied source IDs. Quotes must match retrieved text exactly and be 25 words or shorter. High-risk allegations require a primary/official candidate and more than one publisher host. Qwen 7B provides an independent second opinion using only the already-validated evidence; it cannot add source IDs or quotations. Verdict disagreement, missing second review or model outage downgrades the claim and blocks release.
4. **Autonomous project creation** — Qwen 7B creates targeted research plans; public search discovers source leads; Qwen 14B generates a story blueprint and drafts script sections; Qwen 14B creates visual and sound plans; missing plans for an existing script can also be generated automatically.
5. **Stage reviews** — story, script, visual and sound artifacts are reviewed section by section. Incomplete review is a blocker.
6. **Final output QC** — ffprobe/ffmpeg runtime, resolution, frame rate, stream-duration, black/frozen frame, silence, loudness, true peak and subtitle checks. Rights ledger and factual evidence are mandatory for release.
7. **Learning and implementation** — the daily research workflow runs a cooperative Qwen 7B / Qwen 14B / DeepSeek-R1 assessment of all twelve production stages and publishes a structured roadmap. The daily guarded engineer now reads that report plus its persistent improvement history, implements one small code improvement at a time across the allowlisted research, source-verification, orchestration, QC, topic-scout and production-handoff modules, adds a regression test, runs the complete suite and static security scan, and requires independent DeepSeek and Qwen 14B approval before committing. Rejections and outcomes are persisted so the next cycle can learn from them.
8. **Autonomous topic selection** — a weekly scout searches public US investigative-story leads, has Qwen 7B assess originality, evidence feasibility, visual feasibility and audience demand, and creates a project manifest only when minimum source-diversity and official-record thresholds pass. The workflow then runs the selected project as a second job, so the topic scout does not depend on a human dispatching another workflow.
9. **Automation workflows** — daily free research, weekly topic scouting, autonomous project execution, daily guarded self-improvement, full studio validation, and independent engine/model regression workflows.
10. **Production handoff** — a SHA-256-checksummed Runpod production bundle contains approved source metadata, claim-linked short evidence excerpts, outline, script, visual and audio plans, rights-register template and render settings. It does not create Runpod resources.

## Latest automated validation

The latest completed fast engine regression run [52281639793](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639793) on commit `6ac0945209dd478f786dbd25fafe38e19bb87523` succeeded:

- Python compilation: passed.
- Full repository root Python test suite: **99 passed, 1 warning**.
- `git diff --check`: passed.
- Includes the daily three-model learning-cycle tests and independent DeepSeek/Qwen claim-verification consensus tests (agreement, disagreement downgrade, and missing second opinion).

The suite covers source-verification provenance and quote matching, high-risk corroboration thresholds, subtitle/audio/video QC, missing-plan generation, checksummed production handoff, topic selection and duplication checks, and patch-policy restrictions.

The full v9.8.0 studio ZIP had previously passed its separate package validation: 248 tests, plus 24 subtests. This is separate from the new cloud brain code.

## Not yet proven / not yet connected

- The latest pinned-model three-model CPU smoke test passed at run [52281639896](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639896). Qwen 7B measured 0.637 tokens/sec; Qwen 14B 0.337 tokens/sec; DeepSeek 7B 4.341 tokens/sec. All three returned valid JSON sequentially in 204.74 seconds total; inference cost was $0.
- Qwen 7B and DeepSeek GGUF weights have since been pinned to verified immutable revisions. The revised DeepSeek JSON smoke prompt has been validated with a larger completion-token allowance. The updated pinned-model re-test [52281639896](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52281639896) passed for all three models at zero inference cost; current measured speeds are Qwen 7B 0.637 tokens/sec, Qwen 14B 0.337 tokens/sec and DeepSeek 7B 4.341 tokens/sec.
- The first weekly topic-scout execution [52278703303](https://github.com/briankuriah237-bit/automated-podcast/actions/runs/52278703303) is running its live search and model-selection stage. A selected topic and downstream full project run have not yet been confirmed.
- A complete project run that researches a real topic, drafts the full script, verifies all claims with live model inference, and creates a successful production handoff has not yet been completed.
- Full final video rendering on a funded Runpod GPU with measured quality output.
- Secure YouTube upload/publishing adapter and private channel analytics connection.
- Restore drills and backup persistence for a finished project bundle across the GitHub workflow and Runpod production stages.

The model benchmark, weekly topic scout, project workflow and self-improvement workflow are committed. The weekly topic scout runs at 04:50 UTC (07:50 Kenya time) on Mondays. It selects a project only if there are at least four source URLs across at least three different hosts and at least one official/primary candidate. Candidate scores are provisional model assessments, not measured audience analytics. No Runpod Pod or Serverless endpoint has been created. The last account check returned a zero Runpod balance and no active Pods/endpoints.

## Operating interpretation

This is now an autonomous research/script/production-plan/evidence/QC orchestration foundation, not a proven “Hollywood output” factory yet. A full film cannot be called publishable until the real model run, rights register, source claims and final rendered export all pass their measured gates. The YouTube publishing and Runpod production adapters remain future integration work. Do not mark the whole studio complete based only on the green unit-test suite.


## Self-improvement scope boundary

The daily guarded engineer can implement tested changes in the repository control-plane modules covering research, verification, orchestration, QC, topic scouting and production handoff. The root model adapter, credentials, budgets, workflow permissions, rights/legal gates and publishing gates remain outside its patch scope. The versioned Runpod studio ZIP is still validated as a package, but arbitrary source files inside that ZIP are not yet in the AI patch allowlist; package-level editing and release replacement must be added and validated separately before claiming full autonomous improvement of the rendering workstation.