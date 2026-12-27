# US Investigative Documentary Studio

**Production system:** v9.2.1  
**Audience:** United States  
**Format:** 24–26 minute English-language investigative documentaries

This repository is being repurposed for the documentary studio. The former RSS/podcast automation files and workflow are being removed from the active branch.

## Start here

1. Download the complete v9.2.1 source archive from the release attachment supplied in this conversation.
2. Upload US_Investigative_Documentary_Studio_v9.2.1.zip to this repository's root. The archive is not included in this conversion commit yet.
3. Read FIRST_RUN_PROMPT_US_v9.2.1.md and IMPLEMENTATION_v9.2.1_REPORT.md.
4. After the source ZIP is present, run the Documentary Studio — Validate / Build workflow from Actions.
5. Keep research, asset generation, narration, subtitles, graphics, editing, sound, rendering and QC on the Runpod Linux workstation. The local Windows computer is a remote-desktop client; local signed-in Chrome is used only for manual YouTube Studio upload and approval.

## Workflow

The GitHub Actions workflow is manual-only. It validates the source archive and runs its regression tests. Publishing a container image to GHCR is a separate manual choice; it is not triggered by normal pushes.

## Production rules

- No podcast/RSS/Spreaker publishing workflow remains in the active branch.
- The YouTube helper is restricted to YouTube Studio and does not upload or publish autonomously.
- Apply research, evidence, rights, retention, thumbnail, narration, editing, technical-QC and editorial sign-off gates.
- Keep large media on the persistent Runpod volume and a verified external backup, not in Git.
- Do not provision paid compute or storage until current costs have been reviewed and explicitly approved.

## Deployment status

This commit repurposes the active repository structure and adds the documentary workflow and setup documents. The complete source ZIP still needs to be uploaded to the repository root before the workflow can run. No Docker image has been built or published, no R2 backup target has been configured, and no Runpod Pod has been deployed. The Runpod balance last checked was $0 with no Pods.
