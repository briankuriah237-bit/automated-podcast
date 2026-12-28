# US Investigative Documentary Studio

**Code home:** https://github.com/briankuriah237-bit/automated-podcast

This repository is the permanent code home and automation control plane for the US Investigative Documentary Studio. It is not a hosted website. GitHub runs the free research loop and stores reports. Runpod is reserved for occasional GPU experiments that genuinely need GPU hardware; it is not required for normal research.

## Free research runs automatically

The Free Daily Research — No Runpod Required workflow runs every day at 04:23 UTC (07:23 East Africa Time) and can also be started manually from GitHub Actions.

It uses GitHub-hosted CPU runners and free public web research dependencies to:

- Search eleven documentary production areas: source verification, story selection, titles/thumbnails, visual production, script/retention, editing/sound, narration/subtitles, technical QC, YouTube publishing, analytics/monetization, and security/backups.
- Collect public competitor-video metadata such as title, channel, publication date, duration, public view counts and public engagement signals where available.
- Compare successive public snapshots to estimate changes in public view counts.
- Rank unverified research leads and publish a daily digest, while keeping errors and limitations visible.

Reports are committed to reports/daily-self-improvement/. Search results are discovery leads, not fact-checked evidence. The engine does not clone or execute third-party code, download model weights, or download/copy competitor media. It does not have access to private YouTube impressions, CTR, retention or audience demographics.

This CPU-only loop is free to run on standard GitHub-hosted runners in this public repository. Search providers and YouTube may still rate-limit or change access. It is deterministic collection and ranking, not unlimited free LLM inference: advanced model reasoning or code-generation still requires a separately available model quota or approved GPU experiment.

## GPU experiments are separate and require approval

The GPU Research — Read-only Balance Check workflow is manual only. It can read the Runpod prepaid balance when the optional RUNPOD_API_KEY secret is configured. It cannot create Pods, endpoints, volumes or any other billable resource.

The $4 is reserved for a specific research experiment that has been reviewed and explicitly approved. A balance increase alone never launches paid compute. Production allocation from a research experiment remains $0.00. Do not configure an automatic funding-triggered Pod launcher.

No Runpod API key or publisher token is required for the free daily research workflow. No Runpod resources are currently expected to exist unless separately created and approved.

## Quality, safety and rights controls

- Research leads must be checked against original sources, dates and primary evidence before script use.
- Public competitor metrics are snapshots and incomplete; estimated view velocity is not watch-time retention or audience satisfaction.
- Competitor titles, thumbnails, footage, narration, scripts and other distinctive creative work must not be copied.
- Tool, model, dataset, footage, music and font licences must be reviewed before any production use.
- The free workflow does not install discovered tools or models and does not change production code.
- Existing factual, editorial, rights, security, backup and publishing approval controls remain in place.

## Useful links

- Repository: https://github.com/briankuriah237-bit/automated-podcast
- Actions: https://github.com/briankuriah237-bit/automated-podcast/actions
- Free daily research: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/competitor-watch.yml
- Read-only Runpod balance check: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/self-improvement-daemon.yml
- Daily reports: https://github.com/briankuriah237-bit/automated-podcast/tree/main/reports/daily-self-improvement
