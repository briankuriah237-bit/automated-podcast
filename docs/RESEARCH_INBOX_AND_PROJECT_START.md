# Research Inbox, competitor learning and starting a documentary

## 1. Optional reference material

You do not need to find or submit research materials for the studio to work. Every documentary project independently searches the web for evidence and, after creating its visual plan, searches for relevant image and footage archive/catalogue records. A project can run with empty source_urls and visual_reference_urls.

Use the Research Inbox only when you happen to find a public competitor, video, article, X thread or tutorial that may be useful. The studio will assess its relevance and use it only where it adds value; it will not replace independent research.

The repository is public, so the Research Inbox accepts public URLs, public notes and public PDF/image attachments only. Do not attach private documents, private transcripts, unreleased footage, personal data or confidential material.

1. Open the repository's Issues page.
2. Choose **New issue → Research Inbox — competitor channel or material**.
3. Add public links and a short note. You can also choose **PDF or image attachment (upload after submitting)** and leave the URL field blank when you only have a file to share.
4. Submit the issue.
5. To upload a file, open the issue you just created and scroll to the comment box at the bottom. Drag a PDF or image into the comment box, or paste an image from your clipboard, then post the comment. This is the upload step; GitHub does not provide a file picker inside the initial Issue Form.
6. The Research Inbox automatically runs again when you add an owner-authored comment, reads the attachments and updates its assessment on the issue.

Supported attachments are PDF, JPG/JPEG, PNG, WEBP and GIF. A submission can include up to five files, each no larger than 8 MB. PDF text extraction is limited to the first 20 pages and 4,500 characters; scanned PDFs without selectable text may not be readable. The inbox verifies image file signatures and passes accepted images to OpenAI vision. Unsupported or inaccessible attachments are listed in the assessment.

**Privacy warning:** this repository is public. Issues, comments and uploaded attachments can be viewed by anyone. Do not upload private documents, confidential material, personal data, unreleased footage or anything you do not have permission to share.

The issue workflow only processes submissions created by the repository owner. It extracts a bounded sample of up to eight public YouTube videos, attempts to collect English captions for up to five, reads accessible public article/PDF text and sends up to six public YouTube thumbnail references to OpenAI vision. It does not download competitor video/audio streams. X/Twitter pages may block unauthenticated reading; when that happens, add a short public excerpt in the form.

OpenAI creates a channel profile covering niche, audience promise, content pillars, recurring topics, storytelling, retention patterns, editing/visual conventions, title and thumbnail principles, and recommendations for our 20–30 minute US investigative films. It compares the material with our target format rather than assuming that a competitor's approach is automatically suitable.

The workflow stores a derived profile under **research/library/competitor_profiles/**, and candidate techniques in **research/library/technique_playbook.jsonl**. The issue assessment shows the exact profile path to use in a project manifest. Full article text and raw transcripts are not saved in this public repository.

## 2. Private resources belong in Cloudflare R2

The GitHub Research Inbox is public. Use it only for material you are comfortable making public: public links, public notes and public PDF/image attachments. Do not put private research documents, confidential records, unreleased footage or private audio/video into a GitHub issue.

For your own private source materials—including PDFs, images, screenshots, interview recordings, video clips and audio—use the studio's private Cloudflare R2 resource library instead. Upload to the shared folder or the matching project folder. The next documentary project run will inspect those uploads, decide whether they add value, and use only relevant items. It will still carry out its own independent online research for missing records and counter-evidence.

Setup instructions, bucket layout, supported formats, upload limits and GitHub secret names are in [Cloudflare R2 Resource Library](CLOUDFLARE_RESOURCE_LIBRARY.md). The R2 bucket must remain private; use a read-only access token scoped to that bucket. Audio transcription is disabled by default and requires explicit approval during the project workflow run.

## 3. How the system decides what to change

Each recommendation should be classified as adopt, adapt or reject, with evidence URLs, confidence, the part of the pipeline affected, a proposed change and a measurable acceptance test.

Recommendations that ask for a real source-code or workflow change are passed to the existing guarded self-improvement agent. That agent can read the repository, propose a bounded patch, add a new test, run the test suite and security checks, and obtain two independent OpenAI reviews. It commits a code change only when all required checks pass. A failed or rejected change is not presented as implemented.

The reference channel is a learning source, not a cloning target. The studio may adapt high-level principles such as topic packaging, narrative escalation, contrast or mobile readability. It must not copy scripts, wording, exact thumbnail compositions, logos, footage, artwork, music or other distinctive creative expression. Public views and likes are not private CTR, impressions, retention or watch-time data.

## 4. Giving the studio instructions

You can give instructions in ordinary English. You do not need to learn prompt engineering, use special commands or write technical prompts. Examples:

- "Make the research deeper and use more primary records."
- "Improve the opening so viewers understand the stakes immediately."
- "Make the workflow cheaper without reducing documentary quality."
- "Improve visual variety and find more archival photographs."

You can send these instructions in this ChatGPT conversation. They become part of the automated GitHub workflow only after they are saved into **STUDIO_OPERATING_INSTRUCTIONS.md** or the relevant project configuration; GitHub Actions cannot automatically read an unsaved ChatGPT conversation. The assistant can make that update for you.

Project-specific fields remain available when needed, but you do not need to write a prompt for every film.

- **title** and **topic**: the subject of the documentary.
- **angle_hint**: the particular investigative question or angle.
- **creative_brief**: your detailed instructions to OpenAI. Describe the intended audience promise, tone, pacing, depth, emotional journey, storytelling approach and anything the studio must avoid.
- **competitor_reference_urls**: public channel/video URLs that should remain style references, not factual evidence.
- **competitor_profile_path**: the profile created by the Research Inbox, for example **research/library/competitor_profiles/example-channel.json**.
- **thumbnail_brief**: the thumbnail promise, focal subject, emotion and wording constraints.
- **visual_style_preferences**: the original visual identity and graphic style to use consistently.
- **visual_reference_urls**: optional image, photograph or footage links. OpenAI assesses relevance and checks the item-level licence/permission status. Copyrighted material is not automatically excluded: where no licence covers the intended use, the studio records a case-specific US fair-use assessment for the proposed documentary scene. A fair-use candidate is not automatically legally cleared; uncertain or high-risk cases need permission or qualified review.
- **source_urls**: optional factual-source leads. The system performs its own online research whether this list is empty or not. It checks supplied links for relevance before including them.
- **target_runtime_minutes**: normally 20–30.

The creative brief and saved competitor profile are supplied to the research director, story editor, script writer, visual director, sound editor and thumbnail director. The thumbnail director proposes three original concepts and recommends one.

## 5. How to start your first project

1. Add the OpenAI API key to GitHub: repository **Settings → Secrets and variables → Actions → New repository secret**. Name it exactly **OPENAI_API_KEY**. Never paste it into an issue or commit it to a file.
2. Create **projects/<project-id>/manifest.json** using the template and fill in the project prompts and source links above.
3. Commit the manifest to main. A push that changes **projects/**/**/manifest.json** starts the **Autonomous Documentary Project** workflow automatically. Alternatively, open **Actions → Autonomous Documentary Project → Run workflow**, enter the manifest path and choose whether to approve paid web search and whether to generate one thumbnail image.
4. Download the workflow's **autonomous-documentary-project** artifact. It contains the research dossier, candidate script, source verification, story outline, visual plan, sound plan, thumbnail concept and production handoff where those stages complete.

For the first run, keep paid web search off unless you have deliberately approved its additional API calls. GPT‑6.2 Sol is the default text/research model. The more expensive deep model is off unless separately approved.

## 6. Thumbnail image and final video

The project pipeline now creates the thumbnail concepts as part of the normal OpenAI project run. To render one actual thumbnail image, manually run the workflow and set **Generate one final 16:9 OpenAI thumbnail image** to true. That opt-in makes one low-quality 1536×864 image-generation request using GPT Image 2.6 Flare, with a configured budget target of USD 0.05. The target is not a hard billing cap; actual Image API charges depend on returned token usage. If the option is false, no image-generation request is made; the design specification is still generated.

The image generation API is a separate billed API capability from text generation. Independently discovered image and footage source pages are recorded in **visual_asset_discovery.json**. These are candidate source pages, not downloaded or rights-cleared media; the exact item and licence must be verified before inclusion. OpenAI's image-generation guide documents the Image API endpoint, supported GPT Image models and output-size/quality controls: https://platform.openai.com/docs/guides/image-generation

**Important video boundary:** the current GitHub project workflow produces and verifies the documentary research/script/production package and creates a checksummed Runpod-ready handoff. It does not yet start a Runpod GPU job or render the final MP4 by itself. The Runpod workstation image can be built and published only through its separate manual workflow, but the project-to-Runpod render dispatch still needs to be connected and acceptance-tested on a funded Runpod account. No Pod is created and no Runpod balance is spent by the current project workflow.

The final production stage must still clear facts, asset rights and final MP4/subtitle/audio quality checks before publishing. A generated thumbnail also requires review for truthful wording, accuracy, originality and legibility at mobile size.
