# Autonomous Documentary Projects

Create one folder per documentary project. Copy \`example/manifest.template.json\` to:

\`\`\`
projects/<project-id>/manifest.json
\`\`\`

Then commit the manifest to \`main\`. The **Autonomous Documentary Project — Free AI Brain** workflow starts automatically. You can also start it manually from GitHub Actions and enter the path to the manifest.

## Fully automatic weekly topic discovery

The [Autonomous Weekly Documentary Topic Scout](https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/autonomous-topic-scout.yml) runs every Monday at 07:50 Kenya time. It searches US investigative-story topics, asks Qwen 7B to score the candidate and selects only when at least four public URLs across at least three different hosts and an official/primary-record lead are present. It also checks that the candidate is not a repeat.

When a candidate passes, the workflow creates a manifest under `projects/auto_.../manifest.json` and starts the project pipeline as the next job. No user has to prepare a manifest or press another button. Candidate scores are provisional model assessments, not measured YouTube audience data. If the evidence/search threshold is not met, the system records a report and does not invent a project.

## What the cloud brain does## What the cloud brain does

1. Qwen 7B plans the investigation and builds a set of targeted research queries, including primary-record and counter-evidence searches.
2. The free public search engine gathers candidate URLs. The source collector retrieves bounded public pages/PDFs, records hashes, dates, publisher and provenance.
3. Qwen 14B creates a defensible story outline, then drafts the narration section by section to the requested runtime. It also creates visual and sound plans.
4. DeepSeek-R1 checks factual claims against the retrieved source text. Source IDs must exist, quotes must appear verbatim in the source, and high-risk allegations require a primary/official candidate plus independent corroboration.
5. Qwen 14B reviews the story, script, visual and audio plans; the system checks the completed media, subtitles, rights register and evidence dossier when those paths are supplied.
6. Qwen 7B creates an improvement/repair plan from the defects. Critical factual, rights and final-output QC findings block release.

All model-generated scripts, shotlists and production instructions are candidates until evidence and rights checks clear. A suggested visual is not proof that the asset exists or is licensed. The workflow does not fabricate a source to fill a gap.

## Required project inputs

At minimum, set a real \`title\` or \`topic\`. Seed URLs are optional: the brain creates targeted queries if you leave \`source_urls\` empty. The more specific the topic, people/entities, period and angle, the better the research plan.

For final release QC, also supply:
- \`final_video_path\`: final rendered MP4 within the checked-out workspace.
- \`subtitle_paths\`: final SRT/VTT files.
- \`rights_ledger_path\`: CSV with source URL, creator, licence/legal basis and cleared status.
- \`claims_path\`: optional pre-approved factual claim register; otherwise claims are extracted from the generated script.

Keep large final renders and restricted research materials outside a public Git repository. The project workflow currently expects inputs to be present inside its workspace; large/private media should be handled by the separately configured production environment and mounted into the QC stage.

## Autonomy and limits

No per-documentary human interaction is required by this workflow. It plans, researches, writes, reviews, records defects and creates repair plans itself. It does not yet upload/publish to YouTube: a publisher adapter and secure YouTube credentials have to be configured separately. It also will not bypass unresolved factual, rights, privacy, legal, security or technical blockers.

All three models run locally on a GitHub-hosted CPU runner, one at a time. Model inference has no API charge; the standard public-repository runner is free, but CPU processing is slower than a funded GPU. The production render remains a separate Runpod workload and is not started by this research workflow.
