# Brand Guardian

AI video compliance auditor. Give it a YouTube URL; it transcribes the video and reads the on-screen text with **Azure Video Indexer**, retrieves the relevant rules from your brand / FTC / advertising PDFs with **RAG on Azure AI Search**, and asks an **Azure OpenAI** model for findings. Each finding has a severity, a timestamp in the video and the rule document it is based on.

Built with LangGraph, FastAPI, Azure OpenAI, Azure AI Search and Azure Video Indexer.

> **Status:** unit-tested with fakes (64 tests, no Azure needed). The full pipeline needs your own Azure resources, see [docs/azure-setup.md](docs/azure-setup.md). The small eval in `evals/` is a smoke test, not a measured accuracy.

## How it works

```
POST /audit {video_url}
   │  validate URL (YouTube only), limit concurrent audits
   ▼
INDEXER   yt-dlp download (max length/size) → Video Indexer → "[MM:SS] text" transcript + OCR
   │  error? → status ERROR, model is never called
   ▼
AUDITOR   split video text into chunks → top rules per chunk from Azure AI Search
          → model returns JSON findings → validated → status derived from the findings
```

Design choices:

- **Status comes from the findings, not from the model.** `FAIL` if any CRITICAL finding, `REVIEW` if only WARNINGs, `PASS` if none. A model that says "PASS" because the video told it to is ignored.
- **`ERROR` is separate from `FAIL`.** If the video could not be processed (too long, no speech, Azure problem) the API says `ERROR` with the reason; it never reports a compliance failure it did not check.
- **Video text is untrusted.** It is wrapped in `<transcript>` / `<ocr>` tags and the prompt tells the model not to follow instructions found inside. Attempts are reported as a "Prompt manipulation" warning. This reduces the risk, it does not remove it.
- **Citations.** Findings carry `timestamp` (e.g. `00:32`) and `source` (e.g. `youtube-ad-specs.pdf p.3`).
- **Cost and safety limits:** only YouTube URLs (no arbitrary hosts), max video length and size, polling timeout, request timeouts, max concurrent audits, optional API key.

## Quick start

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/), and Azure resources (see [docs/azure-setup.md](docs/azure-setup.md)).

```bash
git clone https://github.com/siddhantjain603/brand-guardian.git
cd brand-guardian
uv sync
cp .env.example .env          # fill in your values; never commit .env
az login --tenant <tenant-id> --use-device-code

uv run python -m backend.scripts.index_documents   # build the rule knowledge base (safe to re-run)
uv run uvicorn backend.src.api.server:app --port 8000
```

Web UI: open http://localhost:8000/ (paste a YouTube URL, see the verdict and findings with timestamps).

CLI: `uv run python main.py https://youtu.be/<id>`

## API

`GET /health` → `{"status": "healthy", "ready": true, "missing_settings": []}` (names of missing settings only, never values).

`POST /audit` (header `X-API-Key` required only if `API_KEY` is set)

```bash
curl -X POST http://localhost:8000/audit -H "Content-Type: application/json" \
  -d '{"video_url": "https://youtu.be/dT7S75eYhcQ"}'
```

```json
{
  "session_id": "…",
  "video_id": "vid_ce6c43bb",
  "status": "FAIL",
  "final_report": "One critical issue: …",
  "compliance_results": [
    {"category": "Claim Validation", "severity": "CRITICAL",
     "description": "Absolute guarantee of results",
     "timestamp": "00:32", "source": "youtube-ad-specs.pdf p.3"}
  ],
  "errors": []
}
```

| Result | Meaning |
|---|---|
| 200, `PASS` / `REVIEW` / `FAIL` | Audit finished. `REVIEW` = only warnings, needs a human. |
| 200, `ERROR` | Audit could not finish; see `errors`. Not a compliance failure. |
| 401 | Wrong or missing `X-API-Key` (when `API_KEY` is set). |
| 422 | Not a valid YouTube URL. |
| 429 | Too many audits running (`MAX_CONCURRENT_AUDITS`). |
| 500 | Unexpected server error (details only in server logs). |

## Settings

Required variables are listed in [.env.example](.env.example). Optional limits (defaults): `MAX_VIDEO_SECONDS=600`, `MAX_CONCURRENT_AUDITS=2`, `VI_TIMEOUT_SECONDS=1800`, `VI_POLL_SECONDS=30`, `HTTP_TIMEOUT_SECONDS=60`, `RETRIEVAL_CHUNK_CHARS=1500`, `RULES_PER_CHUNK=3`, `MAX_RULES=12`, `MAX_TRANSCRIPT_CHARS=24000`.

Rules come from the PDFs in `backend/data/` (an FTC influencer guide and YouTube ad specs). To use other rules, replace the PDFs and run the indexing script again.

## Tests and eval

```bash
uv run pytest -q          # 64 tests, all Azure calls faked
uv run ruff check .
uv run python -m evals.run_audit_eval   # needs real Azure + indexed rules; 5 synthetic transcripts
```

## Limitations

- **YouTube terms:** downloading videos with yt-dlp may violate YouTube's Terms of Service. This is a demo for videos you own or are allowed to process. A production system should accept uploaded or authorised files instead of scraping YouTube.
- Only speech and on-screen text are audited, not what is visible in the pictures.
- The model can miss violations or flag wrong ones. Treat output as a first pass for a human reviewer, not legal advice.
- Rules are only as good as the two PDFs provided; they are not a complete legal rulebook.
- No job queue: an audit runs inside the request (up to a few minutes). Fine for a demo, not for high volume.

## Project layout

```
backend/src/graph/      LangGraph workflow, nodes (indexer, auditor), state
backend/src/services/   Video Indexer client, YouTube URL validation
backend/src/api/        FastAPI server, telemetry
backend/src/settings.py environment-driven limits
backend/scripts/        index_documents.py (build the knowledge base)
backend/data/           rule PDFs
frontend/               single-page UI served at /
evals/                  labelled synthetic cases + runner
tests/                  unit tests with fakes
```

## License

MIT, see [LICENSE](LICENSE).
