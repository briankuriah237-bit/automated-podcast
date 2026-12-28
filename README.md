# US Investigative Documentary Studio — v9.8.0

**Code home:** https://github.com/briankuriah237-bit/automated-podcast

This is the source-code repository and automation control plane. It is not a hosted web dashboard. GitHub stores source, schedules public research and funding workflows, verifies candidate improvements and stores reports. Runpod supplies temporary GPU compute for research-only sessions and documentary production. The Windows PC is not expected to run heavy models.

## Autonomous workflows

- Daily no-GPU public-resource research across eleven production areas, plus public competitor-video metadata and thumbnail feature analysis. Results are stored in reports/daily-self-improvement/.
- A five-minute Runpod prepaid-balance watcher. After its first baseline poll, each observed $4 net balance increase can queue one research-only GPU session.
- A Runpod agent researches public articles, papers, documentation, repositories, model cards, tutorials and competitor-video signals. It can propose one small, allowlisted code improvement after baseline tests.
- An independent GitHub Actions workflow checks candidate archive diffs, protected files, new regression tests and the full test suite. Only passing candidates are merged.
- A separate manual-only workflow validates the studio ZIP and can optionally build/publish the workstation image. Routine research never builds or publishes an image.

Competitor intelligence uses public information only. It cannot access private impressions, CTR, retention or audience demographics. It does not download or reuse competitor footage, audio, scripts or thumbnails. It extracts general patterns for original work.

## One-time activation

1. Upload US_Investigative_Documentary_Studio_v9.8.0.zip (linked in the setup conversation) to this repository root. This triggers a baseline poll and daily research run when GitHub Actions secrets are already configured.
2. Create a dedicated Runpod API key with billing:read, catalog:read, pods:read and pods:write scopes. Save it as RUNPOD_API_KEY under GitHub Settings → Secrets and variables → Actions.
3. Create a fine-grained GitHub token limited to this repository with Contents: Read and write, Pull requests: Read and write, and Actions: Read and write. Save it as SELF_IMPROVEMENT_GH_TOKEN. Set an expiry and rotate it periodically.
4. Enable GitHub Actions and allow the workflow permissions declared in the workflow files.
5. Run Self-Improvement — Funding Watcher once after both secrets are saved. Confirm the initial Runpod prepaid balance was recorded as baseline. Only then add the next $4. Existing balance is never treated as a new top-up.

Once activated, the daily competitor/resource watch and five-minute funding watcher run without a ChatGPT trigger. If the source ZIP, secrets, Actions or prepaid Runpod balance are unavailable, paid research pauses.

## Cost controls and boundaries

Research allocation is $4 per observed funding event; production allocation from this research budget is always $0. The research Pod has no persistent volume, SSH or exposed ports, and uses a current live GPU-availability check, a server-side stop time, 15% estimate reserve, stop-latency margin, four-hour absolute runtime cap, no restart and terminate-on-exit. It refuses POSTPAID billing.

A stop time is not an exact account-wide invoice guarantee. The five-minute watcher observes net balance changes, not payment webhook events; deposits and spending between polls can be missed or netted together. Top up between research sessions and avoid unrelated Runpod workloads during the session. Search/API coverage and GitHub scheduling are provider-limited.

Autonomy is intentionally bounded: internet content and model outputs are untrusted; the model cannot alter budget, credentials, release, legal/rights, publishing or backup protections, cannot infer commercial rights, and cannot install arbitrary discovered code or weights. These controls protect the studio and cannot safely be removed.

## Useful links

- Repository: https://github.com/briankuriah237-bit/automated-podcast
- Actions: https://github.com/briankuriah237-bit/automated-podcast/actions
- Funding watcher: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/self-improvement-daemon.yml
- Daily research: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/competitor-watch.yml
- Validation / optional workstation image: https://github.com/briankuriah237-bit/automated-podcast/actions/workflows/documentary-studio.yml
