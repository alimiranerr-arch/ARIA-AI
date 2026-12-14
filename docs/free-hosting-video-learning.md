# Free hosting and video learning prototype

## Model and architecture

The user-facing model label is **ARIA Luna 6.5**. This is the project identity, not a claim that ARIA's own weights are trained to version 6.5.

This prototype uses Cloudflare Workers AI for hosted inference and Cloudflare D1 for a small, persistent full-text knowledge library. The text chat uses [`@cf/zai-org/glm-4.7-flash`](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/); video analysis uses [`@cf/google/gemma-4-26b-a4b-it`](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/); speech transcription uses [`@cf/openai/whisper-large-v3-turbo`](https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo/). Those are hosted pretrained models, not ARIA's own model. The current ARIA PyTorch model remains a random-weight research prototype. This deployment does not train its own model weights. Provider model IDs, plan eligibility, and prices can change; verify the [current model catalog](https://developers.cloudflare.com/workers-ai/models/) and [plan requirements](https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/) before deploying.

Cloudflare's Vectorize pricing page lists free monthly quotas, while its Workers pricing page says Vectorize is only available on the paid plan. Because the official pages conflict, this prototype uses D1 FTS5 full-text search instead of depending on Vectorize. Keyword search is less flexible than semantic vector search.

## What the prototype does

- `POST /api/learn/approved` stores text chunks from two explicitly allowlisted sources in D1. It rejects other source IDs.
- `POST /api/chat` searches approved text and produces answers with numbered source citations.
- `POST /api/video/transcribe` transcribes a short, user-authorized audio segment.
- `POST /api/video/lesson` accepts WebVTT captions and up to four timestamped sampled images. It returns study notes and questions. It sees only those samples, not every frame.
- `POST /api/learn/reviewed-video-note` stores a short lesson note only after a person checks it and confirms the rights permit private retrieval use.

The fixed PDF sources are Open Logic Project (CC BY 4.0) and James Main Dixon's original 1891 text (public domain, excluding later editorial additions). No OpenStax, GoalKicker, or other uncleared PDF is included. The local uploader hashes the PDF and refuses files that differ from the reviewed copies. The API checks that the client-supplied SHA-256 string matches its allowlist and reports `client_assertion_matches_allowlist`; it does not receive the PDF or independently verify that submitted text chunks came from it. A holder of `ARIA_API_TOKEN` can submit other text, so protect the token and treat access to it as permission to write into the retrieval library.

All API calls require a secret named `ARIA_API_TOKEN`. Never put it in a public browser app, GitHub, or chat. CORS is not authentication. The PDF uploader sends extracted text chunks to D1; it never uploads the original PDF file to GitHub.

## API rate limit

The Worker applies a weighted limit of 60 units per minute after bearer-token authentication. Text chat and each learning write use 5 units; audio transcription and video analysis use 10. Requests that exceed the limit receive HTTP 429 with a `Retry-After` header. The Cloudflare binding is configured in `cloudflare/wrangler.toml`; deployments without it fail closed with HTTP 503. These limits are approximate and tracked separately in each Cloudflare location, so they reduce bursts but are not a strict global spending cap. All clients using the same server token share one allowance. Cloudflare documents that local rate-limit counters are eventually consistent and may allow some requests above the configured threshold ([Rate Limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)).

## Local PDF rights audit

The library inventory contains 173 PDFs (audit dated 2026-12-14). Two are cleared only for retrieval/search use: one CC BY 4.0 source and the original public-domain 1891 text, excluding later additions. The other 171 are on hold: 80 OpenStax titles require written permission for AI ingestion, 48 GoalKicker files lack a confirmed reuse license, and 43 other files have unresolved rights. These holds mean permission was not verified in this audit; they are not findings that the works are categorically unusable. Retrieval permission is not permission to train or redistribute model weights. The source PDFs and the detailed local audit CSVs are not included in this repository.

## Data handling and privacy

The local retrieval workflow sends the extracted approved text to the configured local Ollama service only; the original PDF stays on disk. The hosted uploader sends extracted text chunks to Cloudflare D1, where the knowledge library persists until an operator removes it. Chat requests, retrieved passages, audio clips, and sampled video frames are sent to Cloudflare Workers AI for inference and are not saved as chat history by this Worker. Cloudflare's Workers AI data-usage page says it processes customer content only as needed to provide standard inference and does not use that content to train models, subject to legal exceptions; it may retain operational metadata such as model identifiers, timestamps, usage, latency, and status. Review Cloudflare's current [Workers AI data-usage terms](https://developers.cloudflare.com/workers-ai/platform/data-usage/) before sending personal, confidential, or sensitive information. Those hosted models are third-party pretrained models; requests do not train ARIA's own weights.

## Free-plan constraints

Cloudflare's published Workers Free limits include 100,000 requests per day, 10 ms CPU time per invocation, and 128 MB memory. Workers AI currently includes 10,000 Neurons per day; model calls fail after that allocation is exhausted. D1's current free quota is 5 million rows read per day, 100,000 rows written per day, and 5 GB total storage across the account. Daily quota limits reset at 00:00 UTC; exceeding the D1 daily quota causes queries to fail until reset. Some AI models require paid billing, so check the model page and account dashboard before switching models.

This is a small prototype, not a dedicated GPU server, guaranteed production SLA, or from-scratch training system. It may stop answering when free quotas run out.

## Run a private local retrieval chat

The local option keeps PDF text, questions, and answers on your computer. It uses SQLite FTS5 for search and an Ollama model you already installed for answers; Ollama must be running locally. This is retrieval over approved reference text, not training ARIA's weights. The helper accepts only the same two hash-pinned PDFs as the hosted uploader. It contacts only loopback Ollama addresses and does not save chat history. Its SQLite file is under `data/`, which Git ignores.

Install the PDF reader, then index one source:

```powershell
python -m pip install pypdf
python -m training.local_rag_chat --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --ingest open-logic-project
python -m training.local_rag_chat --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --ingest dixon-idiomatic-english-1891 --confirm-original-1891-only
```

For Dixon, inspect the file and use the confirmation option only if it contains the original 1891 text without later editorial additions. Select an Ollama model that is already installed:

```powershell
ollama list
python -m training.local_rag_chat --model YOUR-LOCAL-MODEL
```

Ask one question with `--question "Soru metni"`, or start an interactive session. Retrieved passages are shown with page and license attribution. If Ollama or a model is unavailable, the chat cannot answer; the PDF index remains local.

## Deploy

Requires Node.js, a free Cloudflare account, and Wrangler. Keep secrets in Wrangler's secret store.

1. From the repository root, create the D1 database:

   ```powershell
   npx wrangler d1 create aria-luna-knowledge
   ```

2. Copy the returned database ID into `cloudflare/wrangler.toml` in place of `REPLACE_WITH_D1_DATABASE_ID`.
3. Apply the schema:

   ```powershell
   npx wrangler d1 migrations apply aria-luna-knowledge --remote
   ```

4. Add a long random token when Wrangler prompts:

   ```powershell
   npx wrangler secret put ARIA_API_TOKEN
   ```

5. Deploy:

   ```powershell
   npx wrangler deploy
   ```

Wrangler prints the API address ending in `.workers.dev`. Do not share the token. A future browser app needs real server-side sign-in; never ship the bearer token to browser code.

## Chat with ARIA

After deployment, use the terminal client. It sends one question at a time, prints answer citations, and does not save chat history:

```powershell
$env:ARIA_API_URL = "https://YOUR-WORKER.workers.dev"
$env:ARIA_API_TOKEN = Read-Host "Paste the token you saved in Wrangler"
python -m training.chat_cloud_api
```

Type `exit` to close, then clear the local variables:

```powershell
Remove-Item Env:ARIA_API_TOKEN
Remove-Item Env:ARIA_API_URL
```

For one question only, append `--question "Soru metni"`. Do not pass the token as a command-line argument or share it.

## Add the two approved PDFs

Install the local PDF text reader:

```powershell
python -m pip install pypdf
```

Set the API address and token in your PowerShell session, then run one source at a time:

```powershell
$env:ARIA_API_URL = "https://YOUR-WORKER.workers.dev"
$env:ARIA_API_TOKEN = Read-Host "Paste the token you saved in Wrangler"
python -m training.push_approved_pdfs --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --source-id open-logic-project
python -m training.push_approved_pdfs --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --source-id dixon-idiomatic-english-1891 --confirm-original-1891-only
Remove-Item Env:ARIA_API_TOKEN
Remove-Item Env:ARIA_API_URL
```

Review Dixon's PDF to confirm it contains only the original 1891 text before sending it. The confirmation flag is a human check; the script cannot identify later editorial material. An image-only scan needs OCR first.

## Let ARIA study a local video

Install FFmpeg and ensure both `ffmpeg` and `ffprobe` work from PowerShell. The helper processes a local video file you already have permission to use; it does not download a URL. It splits audio into two-minute segments, sends them to Whisper, samples up to four frames across the clip, and sends the timestamped images and transcript to Gemma.

```powershell
python -m training.analyze_local_video --video "C:\Videos\lesson.mp4" --rights-basis owned --save-vtt "data/review/lesson.vtt" --save-lesson "data/review/lesson.json"
```

Use `--rights-basis licensed` or `authorized` only when accurate. The helper accepts clips up to 60 minutes, but the shared AI free allowance may run out sooner. Media is sent to Cloudflare for inference. The worker does not save the video, audio, captions, or sampled frames to D1. ARIA sees only sampled moments and can miss what happens between them.

Video analysis is separate from durable knowledge. To add a short note to ARIA's private search library:

1. Read the generated JSON and check the claims against the video.
2. Edit its `note` field to a concise lesson; fill in `license` and `attribution`. Add `license_url` for a licensed source. Keep the generated `source_id`.
3. Set `review_status` to `"approved"`, `approved_for_rag` and `human_reviewed` to `true`. Set `rights_basis` to `"owned"`, `"public_domain"`, or `"license_permits_derived_notes"` only when supported.
4. Send only that reviewed note:

   ```powershell
   python -m training.publish_reviewed_video_note --reviewed-note "data/review/lesson.json"
   ```

The captions, frames, and original video are not stored by this step. ARIA can retrieve the approved note later, but the model weights are not changed. A public video link alone is not permission for transcription, derivative notes, AI use, or training.

## Official references

- [Workers AI pricing and free daily allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/)
- [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/)
- [D1 Free and Paid availability](https://developers.cloudflare.com/d1/)
- [D1 pricing and quotas](https://developers.cloudflare.com/d1/platform/pricing/)
- [D1 FTS5 support](https://developers.cloudflare.com/d1/sql-api/sql-statements/)
- [Vectorize pricing](https://developers.cloudflare.com/vectorize/platform/pricing/) and [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/) (currently inconsistent about Free-plan access)
- [GLM-4.7-Flash text model](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/)
- [Gemma 4 vision model](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/)
- [Whisper Large v3 Turbo transcription](https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo/)
- [Open Logic Project license](https://openlogicproject.org/olp-license/)
