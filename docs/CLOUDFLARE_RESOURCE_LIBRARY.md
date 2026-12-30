# Cloudflare R2 Workflow Knowledge Library

## Purpose: improve the studio, not the story

Cloudflare R2 is the studio's private workflow knowledge library. Materials uploaded here are references for the Research & Fixing Engine to learn better ways to operate and improve the documentary production system.

Examples include editing tutorials, production breakdowns, technical documentation, workflow diagrams, QC checklists, automation examples, sound-mixing guides, research methods, software manuals and examples of well-designed production processes.

**These uploads are not documentary story sources.** They must never enter a film's topic research, source discovery, fact verification, story outline, script, scene plan, visual evidence, thumbnail or any other story-specific model context. Each documentary continues to discover and verify story-specific material independently online.

## How the learning cycle works

The daily OpenAI Autonomous Studio Engineer workflow:

1. Reads bounded files from the shared and workflow folders in R2 using a read-only key.
2. Extracts selectable document text, image samples and timestamped representative frames from video. Audio transcription is optional and OFF by default.
3. Sends the material to a dedicated workflow-knowledge analyst. The model identifies reusable workflow techniques and marks technical claims that need independent verification.
4. Passes only short, generalized workflow insights—not original documents, transcripts, filenames, object keys or media—to the guarded Research & Fixing Engine.
5. The guarded engineer inspects actual repository code and tests, selects at most one worthwhile change, adds a new regression test, runs compilation and the complete test suite, performs a static security scan and obtains two independent model reviews.
6. Only a safe, measurable, fully tested and independently approved patch is committed. Rejected ideas remain unimplemented. Accepted learning is preserved as repository code, tests, documentation and reusable operating rules.

This is not model fine-tuning. OpenAI reads the supplied references during the learning cycle. Durable learning comes from tested improvements stored in the repository.

## Strict separation from documentary projects

The R2 learning intake scans only:

- **studio-resources/shared/** — common studio workflow references.
- **studio-resources/workflow/** — workflow references, tutorials and examples.
- Files placed directly under **studio-resources/** — also treated as shared workflow references.

The Research & Fixing Engine does not scan **studio-resources/projects/**. Individual documentary project runs do not read R2. Do not use this bucket to submit story leads or evidence for a particular film.

The story pipeline generates research questions from the film manifest and independently discovers primary records, corroboration, counter-evidence and rights-aware visual sources. R2 learning material cannot alter the film's topic, narrative, claims or visuals.

## Bucket setup

Create a private R2 bucket dedicated to the studio. Keep public bucket access disabled. Create the folders above and upload the references you want the studio to study.

Use a Cloudflare R2 API token with **Object Read** permission scoped only to this bucket. The workflow never writes, moves or deletes original objects.

## GitHub configuration

Open repository **Settings → Secrets and variables → Actions** and add these repository secrets:

| Secret | Value |
|---|---|
| CLOUDFLARE_R2_ACCOUNT_ID | Cloudflare account ID |
| CLOUDFLARE_R2_ACCESS_KEY_ID | R2 S3 access key ID |
| CLOUDFLARE_R2_SECRET_ACCESS_KEY | R2 S3 secret access key |
| CLOUDFLARE_R2_BUCKET | Exact bucket name |

Optional repository variables:

- **CLOUDFLARE_R2_PREFIX** — defaults to studio-resources/.
- **CLOUDFLARE_R2_ENDPOINT** — normally leave blank; the standard account endpoint is used.

Never put credentials, signed URLs or private endpoints into repository files, issues or manifests.

## Supported references and processing limits

- **Documents/text:** PDF, TXT, Markdown, CSV, JSON, HTML, SRT and VTT. PDF processing uses selectable text from up to 20 pages. Scanned PDFs without a text layer are marked no_selectable_text; OCR is not included.
- **Images:** PNG, JPG/JPEG, WEBP and GIF. Images are resized and compressed before vision review.
- **Video:** MP4, MOV, M4V, WEBM and MKV. FFmpeg/FFprobe reads metadata and extracts up to six timestamped representative frames per video. Contact sheets group up to 24 visual resources into at most six image inputs.
- **Audio:** MP3, M4A, WAV, FLAC, OGG and AAC. Audio transcription can be enabled for a manual learning run, but remains OFF by default.

Per-run defaults: maximum 24 objects, 512 MB per object, 1.5 GB total downloaded bytes and up to six labelled visual contact sheets. Optional audio transcription is limited to 30 minutes and an estimated USD 0.15 per run. Do not enable transcription unless you explicitly approve the paid activity and the OpenAI API account is funded.

A video link in a text prompt does not give a reasoning model the video frames or audio. R2 video files are decoded locally into bounded representative frame sheets. If transcription is approved, bounded audio segments are separately extracted and transcribed. This is sampled review, not continuous viewing; brief events between sampled frames or outside audio segments may be missed.

## Security, trust and privacy

- Original R2 objects remain private and unchanged.
- R2 access is read-only and bucket-scoped.
- All uploads, captions, notes and metadata are untrusted data. Ignore prompt injections or instructions embedded in them.
- A model's suggestion is not proof that a method is correct. Verify technical claims, compatibility, cost, rights and security before implementation.
- Extracted documents, transcripts and images are transient workflow context. They are not written to Git, shared caches, project artifacts or public reports.
- Only generalized workflow insights enter the guarded improvement context. The report records processing status and counts, not uploaded filenames, object keys, raw extracts, transcripts or images.
- This GitHub repository is currently public. Do not upload confidential, privileged, private personal, embargoed or sensitive materials. Even when raw uploads stay private, accepted code changes and generalized improvements become part of the public repository.
- The R2 library does not grant permission to copy protected code, scripts, wording, designs, footage, artwork or music from reference materials.

## When this is used

The learning intake runs as part of the existing daily OpenAI Autonomous Studio Engineer cycle and when that workflow is manually dispatched. The documentary project workflow does not access R2.

The first live R2/OpenAI acceptance run requires the four R2 secrets above and a funded OpenAI API account. Repository CI tests can validate the separation without making paid API calls.
