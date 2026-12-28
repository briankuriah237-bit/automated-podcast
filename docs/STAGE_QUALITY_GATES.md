# Documentary Studio — Stage Quality Gate Standard

Version: 1.0  
Purpose: define what "top-tier" means in observable terms instead of treating a successful script run or a high average score as proof of quality.

## How the gates work

Every documentary must pass the applicable gates at the stage where the evidence exists. A stage is not marked complete because a folder or module exists. A static inventory is only a discovery hint. Functional acceptance requires a test, measured artifact, or signed review.

- **Critical failure:** stop progression until corrected. Examples: unsupported material allegation, unlicensed asset, missing source for a consequential factual claim, corrupted export, broken audio/video synchronization, or failed backup restore.
- **Major failure:** fix before publication. Examples: incomplete story evidence, inaudible dialogue, mismatched visuals, missing captions, or upload metadata errors.
- **Minor issue:** log and fix where practical; do not hide it inside an average score.
- **Not measured:** never convert missing data into a pass. Record the missing measurement and the person/tool needed to assess it.

A documentary only receives an overall pass when every critical gate is clear. Scores are diagnostic, not a way to average away a serious defect.

## Stage requirements

### 01 — Investigative research and evidence

**Required evidence:** a source ledger and claim-to-source map; original publication date and event date distinguished; primary records identified; corroboration and contradictions recorded; source reliability and limitations explained; relevant people/entities and legal sensitivities identified.

**Acceptance:** every material factual claim in the script maps to a traceable source; consequential claims are corroborated independently where feasible; unresolved conflicts and uncertainty are explicit; no source is represented as read or verified when it was not.

**Measurements:** claim-source coverage, primary-source share, independent corroboration count, unresolved contradiction count, source recency, and missing provenance fields.

### 02 — Story selection and development

**Required evidence:** a documented angle, novelty comparison, audience-demand evidence, competitor saturation sample, narrative engine, evidence feasibility, visual feasibility, rights/legal risk, and cost estimate.

**Acceptance:** the chosen story has a defensible original angle; audience demand is supported by multiple signals rather than one viral video; evidence is available; competition and differentiation are understood; legal/ethical risks and production costs are explicit.

**Measurements:** originality rubric, evidence-feasibility score, demand signal coverage, comparable-video sample size, differentiation statement, production-cost estimate, and risk register.

### 03 — Script and editorial design

**Required evidence:** structured outline, source-linked claims, chronology, character/stakeholder map, chapter/act progression, counter-evidence, uncertainty language, and a clear ending.

**Acceptance:** the script is designed for a 20–30 minute documentary (normally 24–26 minutes), with runtime calculated from the actual narration rate; no invented quotations, scenes, or certainty; every material factual assertion is source-linked; the opening establishes a real question and the ending resolves or honestly limits it.

**Measurements:** estimated and recorded runtime, claim-source coverage, chronology consistency, unsupported-claim count, quote provenance, chapter transitions, repeated information, and editorial/legal review status.

### 04 — Visual research and asset rights

**Required evidence:** an asset register containing source URL/provider, creator, acquisition date, licence/permission, allowed use, attribution requirements, edits, and the scene/claim it supports.

**Acceptance:** 100% of assets in the final export have documented rights or a confirmed legal basis; visuals accurately represent the narration; recreations and illustrative material are labelled where needed; no competitor creative assets are copied.

**Measurements:** rights-ledger coverage, missing provenance count, attribution completeness, visual-to-script match, duplicate-shot rate, and resolution/aspect-ratio checks.

### 05 — Thumbnail and title packaging

**Required evidence:** final rendered thumbnail, title alternatives, rationale, accuracy check, rights record, and small-screen preview.

**Acceptance:** thumbnail remains legible at mobile size; one clear focal point; visual curiosity without misrepresentation; title and thumbnail complement rather than repeat each other; neither implies evidence the documentary does not contain.

**Measurements:** small-preview readability review, contrast/legibility review, promise-to-content accuracy, asset-rights status, and post-publish impressions/CTR compared with the channel's own baseline.

### 06 — Narration and subtitles

**Required evidence:** approved narration text/audio, voice and pronunciation notes, pronunciation dictionary for names, transcript, timed subtitles, and audio quality checks.

**Acceptance:** narration is intelligible, natural and consistent; no clipped words, missing lines, mispronounced key names, or synthetic artifacts that impair comprehension; subtitles match the final spoken audio and are readable.

**Measurements:** speech intelligibility review, pronunciation exception count, word/timestamp alignment, subtitle mismatch count, clipping/noise checks, and voice consistency review.

### 07 — Editing and compositing

**Required evidence:** versioned timeline/project, media manifest, scene and shot map, graphics source files, render settings, and an export record.

**Acceptance:** every visual supports the story; editing creates understandable chronology and deliberate pacing; no unmotivated repeated filler, broken transitions, accidental black frames, frozen frames, mismatched aspect ratios, or unsynchronised media; motion graphics and maps are factually accurate.

**Measurements:** shot/scene coverage, visual-to-narration alignment, repeated-shot rate, black/freeze detection, render reproducibility, frame-rate/resolution checks, and export integrity.

### 08 — Sound design and final mix

**Required evidence:** dialogue/music/effects stems or documented mix, loudness analysis, true-peak analysis, and final playback review on more than one listening setup.

**Acceptance:** dialogue remains clear over music/effects; no clipping, abrupt level jumps, unwanted silence, hum, pops, or distracting noise; loudness and true peak conform to the selected delivery specification, which must be recorded rather than guessed.

**Measurements:** integrated loudness, loudness range where applicable, true peak, clipping count, silence anomalies, dialogue-to-background balance, and sync.

### 09 — Technical and editorial quality control

**Required evidence:** automated QC report, complete regression suite result, manual full-length playback checklist, subtitle review, source/rights review, and final approval record.

**Acceptance:** zero unresolved critical or major defects; no failed automated tests; no black/frozen frames or audio-sync faults left unexplained; factual, legal, and rights reviews are recorded; final export matches the approved project version.

**Measurements:** test pass/fail counts, black/freeze/silence events, sync offset, media probe results, subtitle error count, unresolved issue count, and approval sign-offs.

### 10 — Compute and runtime safety

**Required evidence:** declared resource budget, job timeout, storage plan, checkpoint strategy, and an explicit shutdown/cleanup result.

**Acceptance:** no paid resource is launched without explicit approval; budget ceilings are checked before starting; failed jobs clean up or stop safely; production and research budgets remain separated.

**Measurements:** estimated vs actual cost, runtime, peak disk use, checkpoint age, orphan-resource count, and shutdown confirmation.

### 11 — YouTube packaging and publishing

**Required evidence:** final title, description, chapters, thumbnail, captions, language/category, visibility choice, upload ID/status, and a human publishing approval.

**Acceptance:** correct final file and metadata are uploaded; captions and chapters are present and accurate; rights and policy checks are complete; publishing is not triggered by the research engine.

**Measurements:** metadata completeness, thumbnail upload status, caption status, processing status, final playback verification, and approval timestamp.

### 12 — Analytics, learning, recovery and distribution

**Required evidence:** post-publish analytics snapshot; baseline comparison; incident/change log; checksummed project and final files; backup copy; and a restore test.

**Acceptance:** performance decisions use channel-specific baseline data and adequate sample sizes; changes have a written hypothesis and a before/after comparison; backups are restorable; a failed experiment can be rolled back without losing the project.

**Measurements:** impressions, CTR, first-30-second retention, average view duration, retention curve, returning viewers, subscribers per view, experiment sample size, backup verification, restore duration, and rollback status.

## Autonomous repair policy

The engine may autonomously correct only deterministic, narrowly allowlisted maintenance defects whose correction is unambiguous and covered by tests. It must create a reproducible finding for everything else, make changes on an isolated branch or candidate patch, run relevant tests, and preserve the original state. It must never silently weaken a quality gate, rewrite factual claims, remove rights safeguards, bypass human publishing approval, or install a discovered tool/model without licence, security, compatibility, and cost review.

## What the current static audit can and cannot prove

The current engine scans ZIP contents, stage folders, code/text files and public research metadata. Static capability matches are only hints that a capability may be represented in the package. They do not prove that the feature executes correctly, that a finished documentary is good, or that a source claim is true. Functional tests and per-documentary artifact measurements remain mandatory.
