# SpendLens AI — Intelligent Expense Tracking Agent

FE524 final project: an AI-powered expense tracker. It turns receipt photos and PDF invoices into
validated expense records, computes analytics with SQL, and answers questions about your spending
with a RAG chatbot built on native function calling.

- **Receipt extraction:** OpenCV/Pillow preprocessing → Tesseract OCR → TrOCR handwriting → one
  multimodal `client.responses.parse()` call with a Pydantic schema → deterministic `Decimal`
  validation → duplicate detection → review screen.
- **Storage:** SQLite stores everything, with amounts in integer cents. ChromaDB (cosine distance)
  stores explicit `client.embeddings.create()` vectors for confirmed receipts only.
- **Assistant:** the professor's three-part function-calling pattern (JSON tools →
  Python functions → explicit loop with a `tool_function_map`). No agent framework. The backend
  validates every number and every cited source before an answer reaches the user.
- **Evaluation:** traditional vs. multimodal vs. hybrid extraction, zero-shot vs. few-shot vs.
  retrieval few-shot vs. KNN categorization, RAG precision@k / recall@k, and chatbot accuracy.

---

## 1. Setup (Windows, PowerShell or Windows Terminal, not Command Prompt)

### Prerequisites

```powershell
# uv (Python project manager)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Node.js LTS (for the frontend)
winget install OpenJS.NodeJS.LTS

# Tesseract OCR (printed-text OCR). Run from an *administrator* terminal:
winget install --id UB-Mannheim.TesseractOCR
```

Tesseract installs to `C:\Program Files\Tesseract-OCR`. The backend checks that folder, your `PATH`,
and the `TESSERACT_CMD` setting. To put it on `PATH` for the current session:

```powershell
$env:Path += ";C:\Program Files\Tesseract-OCR"
tesseract --version
```

Or set it permanently in `.env`: `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`.
If Tesseract is missing, the app still works. The OCR stage is skipped and marked "skipped" in the
UI, and extraction uses the image, TrOCR and the multimodal model.

### Backend

```powershell
cd spendlens-ai
uv sync                                  # creates .venv (Python 3.12) from pyproject.toml + uv.lock
Copy-Item .env.example .env              # then put your key in .env (or rename the course fe524a.env to .env)
.venv\Scripts\Activate.ps1               # optional: every command below also works with `uv run`
uv run uvicorn app.main:app --reload     # http://127.0.0.1:8000  (API docs at /docs)
```

> **TrOCR model download:** the first receipt you process downloads
> `microsoft/trocr-base-handwritten` (about 1.3 GB) from Hugging Face into your user cache. That
> first upload takes a few minutes. Later uploads load the cached model. Set `TROCR_ENABLED=false`
> to skip handwriting recognition.

`requirements.txt` is a pip-compatible export (`uv export -o requirements.txt`) for anyone not using uv.

### Frontend (second terminal)

```powershell
cd spendlens-ai\frontend
npm install
npm run dev                              # http://localhost:5173  (proxies /api to :8000)
```

Open http://localhost:5173. To try the app quickly, go to **Settings → Load demo data**. This adds
about 70 synthetic receipts, labeled "demo" and removable with **Clear demo data**. Then upload real
receipts from `samples/`.

### Tests and evaluation

```powershell
uv run pytest                            # 37 offline tests (no API calls: mocked client + fake embeddings)
uv run python -m evaluation.run_eval     # full evaluation (calls the API, ~10-15 min), writes evaluation/results/
```

The **AI Evaluation** tab reads `evaluation/results/latest.json`. Before the first run it shows the
command above instead of any numbers.

---

## 2. How the FE524 course patterns are used

| Course pattern | Where |
|---|---|
| Pydantic Settings + `SecretStr`, explicit `OpenAI(api_key=...)` (Weeks 1–2) | `backend/app/config.py` |
| uv project, `uv.lock`, exported `requirements.txt`, `uv run` (Weeks 1, 3) | `pyproject.toml`, this README |
| `# Identity / # Instructions / # Examples` developer prompts with XML-tagged ids (Weeks 1–2, 10) | `app/prompts/extraction.py`, `app/categorization/categorizer.py`, `app/prompts/assistant.py` |
| User/assistant message-pair few-shot (Week 1 transaction classifier) | `categorizer.message_pairs` |
| Few-shot examples match modality: base64 image + OCR text in, JSON out (Week 5) | `app/extraction/llm_extract.py`, `app/prompts/examples/` |
| Structured Outputs: `responses.parse(text_format=...)`, `output_parsed`, nullable fields, money as strings → `Decimal` (Week 5) | `app/structure/schema.py`, `app/validation/money.py` |
| PyMuPDF `get_text()` then `Matrix(2.0, 2.0)` → PNG bytes → base64 `input_image` (Weeks 3, 5) | `app/ocr/pdf.py`, `app/extraction/pipeline.py` |
| Function calling: Part 1 JSON tools (`strict`), Part 2 Python functions, Part 3 explicit loop with `tool_function_map` and `input_list` (Weeks 7–8, 12–13) | `app/agent/tools_schema.py`, `tools_impl.py`, `loop.py` |
| `client.embeddings.create(..., encoding_format="float")`, Chroma `PersistentClient` with cosine distance, explicit `embeddings=` (Weeks 9–10) | `app/rag/embeddings.py`, `app/rag/vector_store.py` |
| `<retrieved_knowledge id=...>` context, retrieval few-shot, overlapping `range()` chunking, `tiktoken` caps (Weeks 5, 9–10) | `app/rag/`, `categorizer.retrieval_few_shot`, `agent/loop.cap_result` |
| Running `input_list` per turn; server-side compaction with a history-trimming fallback (Week 12) | `app/agent/loop.py`, `app/agent/chat.py` |
| Polars + scikit-learn `classification_report`, `glob` over the dataset, pipeline comparison (HW4, Week 10) | `evaluation/run_eval.py` |

Not used, on purpose (§0.11): CLI/bash/web tools, MCP, local llama.cpp, DuckDB, raw HTTP calls.

---

## 3. Architecture

```
backend/app/
  config.py              Pydantic Settings (SecretStr) + OpenAI client
  context.py             active SQLite file / Chroma collection (the evaluation uses its own)
  structure/schema.py    every Pydantic schema (LLM outputs, validation, API bodies)
  prompts/               developer prompts + few-shot example images and JSON
  ocr/                   preprocess.py, tesseract.py, trocr.py, pdf.py
  extraction/            ocr_stage.py, llm_extract.py, deterministic_parser.py (regex baseline), pipeline.py
  validation/            money.py (Decimal/cents), checks.py, duplicates.py
  categorization/        zero-shot, message pairs, static few-shot, retrieval few-shot, KNN
  db/                    SQLite schema + repository (parameterized SQL only)
  rag/                   chunking.py, embeddings.py, vector_store.py, sanitize.py
  agent/                 tools_schema.py (Part 1), tools_impl.py (Part 2), loop.py (Part 3), args.py, validators.py, chat.py
  analytics/metrics.py   dashboard SQL
  api/                   FastAPI routers
  receipts_service.py    upload → pending → confirm/edit/delete with SQLite ↔ Chroma sync
  demo.py                load / clear clearly labeled demo data
backend/tests/           pytest suite
evaluation/              dataset/, ground_truth/, run_eval.py, results/
frontend/                React + TypeScript + Vite + Tailwind + shadcn-style components + Recharts + Framer Motion
scripts/generate_samples.py   renders the sample receipts, few-shot examples and ground truth
samples/                 receipts to try in the Upload tab
```

### Receipt lifecycle
1. **Upload** (`POST /api/receipts/upload`): the original file is saved untouched and a background
   job runs the five stages. The UI polls `GET /api/jobs/{id}` to show progress.
2. The receipt is saved as **pending**, with extraction JSON, validation issues and duplicate
   warnings. Pending receipts never reach analytics or the assistant.
3. **Review**: a split screen with the zoomable original on the left and editable fields on the
   right. Missing fields are amber, uncertain fields get a "needs review" badge with the model's
   note, and inconsistent totals are red with computed vs. extracted values.
4. **Confirm**: blocking checks run, then the receipt's chunks are embedded and upserted
   (`receipt-{id}-summary`, `-items-{n}`, `-note-{n}`). If indexing fails, the status rolls back to
   pending.
5. **Edit / delete** keep Chroma in sync. Edits delete and re-embed the chunks; deletes remove
   chunks and rows in one service function. **Settings → Rebuild vector index** re-embeds
   everything from SQLite.

### Hallucination controls (enforced by the backend, not only by the prompt)
- **Grounding.** A financial question answered without any tool call is retried with
  `tool_choice="required"`.
- **Numeric validation.** Every amount and count in the answer is extracted with `re` and matched
  against this turn's tool results. A mismatch triggers one corrective re-ask. If numbers are still
  unsupported, the answer is replaced by a deterministic template built from the tool results.
- **Source validation.** Cited receipt ids must appear in tool outputs and still exist in SQLite at
  response time.
- **Structured final answer.** `responses.parse(text_format=ChatAnswer)`. Charts are drawn from
  verified tool rows: the model only says which rows to plot.
- **Abstention.** When every tool returns no matching records, the backend answers that the records
  don't contain enough information. This is a different answer from "matching records totaling $0.00".
- **Untrusted text.** Receipt text is wrapped in XML tags and neutralized before entering any prompt.
- **Currencies.** Totals are never summed across currencies. Every query groups by currency.

---

## 4. Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | — | Required. Never sent to the frontend. |
| `OPENAI_MODEL` / `OPENAI_REASONING_EFFORT` | `gpt-6-luna` / `low` | Model for extraction, categorization and chat |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embeddings |
| `OPENAI_BASE_URL` | unset | Optional course endpoint |
| `TESSERACT_CMD` | auto-detect | Path to `tesseract.exe` |
| `TROCR_ENABLED`, `TROCR_MAX_REGIONS` | `true`, `8` | Handwriting recognition |
| `MAX_TOOL_STEPS` | `6` | Tool-loop budget |
| `COMPACTION_ENABLED`, `COMPACT_THRESHOLD` | `true`, `200000` | Server-side compaction; falls back to trimming to `HISTORY_MAX_TURNS` |
| `HISTORY_MAX_TURNS` | `6` | Past chat turns re-sent with each question |
| `MAX_TOOL_OUTPUT_TOKENS`, `RETRIEVED_CONTEXT_TOKENS` | `1500`, `800` | tiktoken caps on each tool result and on `<retrieved_knowledge>` |
| `EXTRACTION_EXAMPLES`, `EXAMPLE_IMAGE_DETAIL` | `4`, `low` | Few-shot receipts per extraction and the detail of their images |
| `CATEGORIZE_SKIP_CONFIDENCE` | `0.85` | Skip the categorization call when extraction is this confident and kNN agrees |
| `PROMPT_CACHE_KEY` | `spendlens` | Groups requests with the same static prefix for OpenAI prompt caching |

### Using your own key

Put your key in `.env` as `OPENAI_API_KEY=...` (keep `OPENAI_MODEL=gpt-6-luna`). If your key is for a
course or proxy endpoint, also set `OPENAI_BASE_URL`. Restart the backend after editing `.env`.

### Token usage

`uv run python scripts/measure_tokens.py <tag>` runs a fixed workload (3 receipts, 4 chat questions on
demo data) against the real API and writes `evaluation/results/tokens_<tag>.json`. What keeps usage low:

* **Chat:** every tool-loop step is `responses.parse(tools=..., text_format=ChatAnswer)`, so the step that
  stops calling tools is already the final structured answer (no extra full-context call). Tool results
  are compact JSON, capped with tiktoken; only the last `HISTORY_MAX_TURNS` turns are re-sent.
* **Extraction:** few-shot examples use compact JSON and low-detail images (their OCR text and JSON carry
  the lesson); the static prefix is identical across requests, so it is served from the prompt cache.
* **Categorization:** the extraction call already suggests a category; the separate LLM call runs only
  if that suggestion is below `CATEGORIZE_SKIP_CONFIDENCE` or disagrees with an embedding kNN vote.

Data lives in `data/` (SQLite `spendlens.db`, `chroma/`, `uploads/`). Delete that folder to start over.
