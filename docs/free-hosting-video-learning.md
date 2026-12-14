# Free hosting and media learning prototype

## Decision

This prototype uses Cloudflare Workers AI for hosted text inference and Cloudflare D1 for a small, persistent full-text knowledge library. It does not use Cloudflare Vectorize because the current Vectorize pricing page lists it as paid-plan only. D1 and Workers AI both have free allocations, with daily limits.

Cloudflare Workers is serverless, not a dedicated GPU server. Workers AI runs a separately hosted pretrained model. The current ARIA PyTorch model remains a research prototype with random initialization; this deployment does not train ARIA's own weights.

## What the prototype does

- `POST /api/learn/approved` stores text chunks from two explicitly allowlisted sources in D1. It rejects other source IDs.
- `POST /api/chat` searches approved text with D1 FTS5 and asks the hosted model to answer with numbered source citations.
- `POST /api/video/lesson` accepts a permitted WebVTT caption file, then creates timestamped study notes and questions. It processes captions only; it does not receive or watch video frames, store the captions, or change model weights.
- All API calls require a server secret named `ARIA_API_TOKEN`. Never put it in a public browser app, GitHub, or chat. CORS is not authentication.

The fixed sources are:
1. Open Logic Project, CC BY 4.0. Answers must retain attribution and identify changes where applicable.
2. James Main Dixon, 1891. Only the original historical text is allowlisted; modern editorial additions are not.

No OpenStax, GoalKicker, or other uncleared PDF is included.

## Free-plan constraints

Cloudflare's published Workers Free limits currently include 100,000 requests per day, 10 ms CPU time per invocation, and 128 MB memory. Workers AI currently includes 10,000 Neurons per day; calls fail after the free daily allocation is exhausted. Some models require paid billing, so check the model page and your dashboard before switching models. D1 is available on Free, but its read, write, and storage quotas also apply. This is suitable for a small prototype, not a guaranteed production SLA or large-scale model training.

The configured chat model is `@cf/zai-org/glm-4.7-flash`, which Cloudflare documents as multilingual and hosted. Model catalogs and quotas change; check the current official pages before deploying.

## Deploy

Requires Node.js, a free Cloudflare account, and the Wrangler CLI. Keep secrets in Wrangler's secret store.

1. In the repository root, create the D1 database:

   ```powershell
   npx wrangler d1 create aria-luna-knowledge
   ```

2. Copy the returned database ID into `cloudflare/wrangler.toml` in place of `REPLACE_WITH_D1_DATABASE_ID`.
3. Apply the schema:

   ```powershell
   npx wrangler d1 execute aria-luna-knowledge --remote --file=cloudflare/migrations/0001_knowledge.sql
   ```

4. Add a long random token when Wrangler prompts:

   ```powershell
   npx wrangler secret put ARIA_API_TOKEN
   ```

5. Deploy:

   ```powershell
   npx wrangler deploy
   ```

Wrangler prints the API address ending in `.workers.dev`. Do not share the token. To use the API from a future browser app, add a real server-side sign-in/session layer; do not ship the bearer token to the browser.

## Add the two approved PDFs

Install the local PDF text reader:

```powershell
python -m pip install pypdf
```

Set the API address and token in the local PowerShell session, then run one source at a time. The script reads the original PDFs from the library folder, sends text chunks to D1, and does not copy the PDF files to GitHub. The token is read from the environment.

```powershell
$env:ARIA_API_URL = "https://YOUR-WORKER.workers.dev"
$env:ARIA_API_TOKEN = Read-Host "Paste the token you saved in Wrangler"
python -m training.push_approved_pdfs --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --source-id open-logic-project
python -m training.push_approved_pdfs --library-root "C:\path\to\ARIA MEGA EĞİTİM PAKETİ" --source-id dixon-idiomatic-english-1891 --confirm-original-1891-only
Remove-Item Env:ARIA_API_TOKEN
Remove-Item Env:ARIA_API_URL
```

Before sending the Dixon source, inspect that the PDF contains only the original historical text. The confirmation flag is a human check; the script cannot identify later editorial material. An image-only scan will need OCR first and is not silently sent.

## Letting ARIA study videos

For this first deployed step, provide a WebVTT caption file from a video you own or have permission to process. The endpoint returns an explanation, key ideas, timestamp references, and quiz questions. It does not save this lesson into the PDF library. A future reviewed workflow can let the user approve notes, then add them as a separate authorized learning source.

To make ARIA actually analyze what appears on screen, the next step is a local video processor for user-owned/licensed files: extract the audio, produce timestamped speech with Whisper, sample frames at intervals, and send those frames with timestamps to a vision-capable model. Combine visual observations with the transcript before generating a lesson. The current endpoint does not yet implement this visual step. Do not download public videos or bypass platform controls; a public link alone is not permission.

## Official references

- [Workers AI pricing and free daily allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/)
- [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/)
- [D1 Free and Paid availability](https://developers.cloudflare.com/d1/)
- [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/)
- [D1 FTS5 support](https://developers.cloudflare.com/d1/sql-api/sql-statements/)
- [GLM-4.7-Flash model details](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/)
- [Open Logic Project license](https://openlogicproject.org/olp-license/)
