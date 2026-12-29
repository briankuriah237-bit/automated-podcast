# Research Inbox, competitor learning and starting a documentary

## 1. Submit the competitor you found

The repository is public, so the Research Inbox accepts public URLs and public notes only. Do not attach private documents, private transcripts, unreleased footage, personal data or confidential material.

1. Open the repository's Issues page.
2. Choose **New issue → Research Inbox — competitor channel or material**.
3. Paste the competitor's YouTube channel URL. You can add individual videos, articles and public X/Twitter links in the same submission.
4. Select **Assess the whole channel and entire studio workflow**. Also select the specific topics you care about, such as niche, story structure, retention and thumbnail creation.
5. Explain what caught your attention and submit.

The issue workflow only processes submissions created by the repository owner. It extracts a bounded sample of up to eight public YouTube videos, attempts to collect English captions for up to five, reads accessible public article/PDF text and sends up to six public YouTube thumbnail references to OpenAI vision. It does not download competitor video/audio streams. X/Twitter pages may block unauthenticated reading; when that happens, add a short public excerpt in the form.

OpenAI creates a channel profile covering niche, audience promise, content pillars, recurring topics, storytelling, retention patterns, editing/visual conventions, title and thumbnail principles, and recommendations for our 20–30 minute US investigative films. It compares the material with our target format rather than assuming that a competitor's approach is automatically suitable.

The workflow stores a derived profile under **research/library/competitor_profiles/**, and candidate techniques in **research/library/technique_playbook.jsonl**. The issue assessment shows the exact profile path to use in a project manifest. Full article text and raw transcripts are not saved in this public repository.

## 2. How the system decides what to change

Each recommendation should be classified as adopt, adapt or reject, with evidence URLs, confidence, the part of the pipeline affected, a proposed change and a measurable acceptance test.

Recommendations that ask for a real source-code or workflow change are passed to the existing guarded self-improvement agent. That agent can read the repository, propose a bounded patch, add a new test, run the test suite and security checks, and obtain two independent OpenAI reviews. It commits a code change only when all required checks pass. A failed or rejected change is not presented as implemented.

The reference channel is a learning source, not a cloning target. The studio may adapt high-level principles such as topic packaging, narrative escalation, contrast or mobile readability. It must not copy scripts, wording, exact thumbnail compositions, logos, footage, artwork, music or other distinctive creative expression. Public views and likes are not private CTR, impressions, retention or watch-time data.

## 3. Where you enter your prompts

Prompts for a particular film go into that film's project manifest:

**projects/<project-id>/manifest.json**

Start by copying **projects/example/manifest.template.json** into a new project folder, for example **projects/first-film/manifest.json**.

Fill in these fields:

- **title** and **topic**: the subject of the documentary.
- **angle_hint**: the particular investigative question or angle.
- **creative_brief**: your detailed instructions to OpenAI. Describe the intended audience promise, tone, pacing, depth, emotional journey, storytelling approach and anything the studio must avoid.
- **competitor_reference_urls**: public channel/video URLs that should remain style references, not factual evidence.
- **competitor_profile_path**: the profile created by the Research Inbox, for example **research/library/competitor_profiles/example-channel.json**.
- **thumbnail_brief**: the thumbnail promise, focal subject, emotion and wording constraints.
- **visual_style_preferences**: the original visual identity and graphic style to use consistently.
- **source_urls**: factual sources for this film. Give preference to primary documents, court filings, official records and credible independent reporting. Keep competitor references separate from factual source URLs.
- **target_runtime_minutes**: normally 20–30.

The creative brief and saved competitor profile are supplied to the research director, story editor, script writer, visual director, sound editor and thumbnail director. The thumbnail director proposes three original concepts and recommends one.

## 4. How to start your first project

1. Add the OpenAI API key to GitHub: repository **Settings → Secrets and variables → Actions → New repository secret**. Name it exactly **OPENAI_API_KEY**. Never paste it into an issue or commit it to a file.
2. Create **projects/<project-id>/manifest.json** using the template and fill in the project prompts and source links above.
3. Commit the manifest to main. A push that changes **projects/**/**/manifest.json** starts the **Autonomous Documentary Project** workflow automatically. Alternatively, open **Actions → Autonomous Documentary Project → Run workflow**, enter the manifest path and choose whether to approve paid web search and whether to generate one thumbnail image.
4. Download the workflow's **autonomous-documentary-project** artifact. It contains the research dossier, candidate script, source verification, story outline, visual plan, sound plan, thumbnail concept and production handoff where those stages complete.

For the first run, keep paid web search off unless you have deliberately approved its additional API calls. GPT‑6.2 Sol is the default text/research model. The more expensive deep model is off unless separately approved.

## 5. Thumbnail image and final video

The project pipeline now creates the thumbnail concepts as part of the normal OpenAI project run. To render one actual thumbnail image, manually run the workflow and set **Generate one final 16:9 OpenAI thumbnail image** to true. That opt-in makes one low-quality 1536×864 image-generation request using GPT Image 2.6 Flare, with a configured budget target of USD 0.05. The target is not a hard billing cap; actual Image API charges depend on returned token usage. If the option is false, no image-generation request is made; the design specification is still generated.

The image generation API is a separate billed API capability from text generation. OpenAI's image-generation guide documents the Image API endpoint, supported GPT Image models and output-size/quality controls: https://platform.openai.com/docs/guides/image-generation

**Important video boundary:** the current GitHub project workflow produces and verifies the documentary research/script/production package and creates a checksummed Runpod-ready handoff. It does not yet start a Runpod GPU job or render the final MP4 by itself. The Runpod workstation image can be built and published only through its separate manual workflow, but the project-to-Runpod render dispatch still needs to be connected and acceptance-tested on a funded Runpod account. No Pod is created and no Runpod balance is spent by the current project workflow.

The final production stage must still clear facts, asset rights and final MP4/subtitle/audio quality checks before publishing. A generated thumbnail also requires review for truthful wording, accuracy, originality and legibility at mobile size.
