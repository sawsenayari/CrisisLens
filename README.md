# CrisisLens

CrisisLens is a local-first application for organizing and prioritizing emergency reports. Operators can submit text, photos, voice recordings, or a combination. CrisisLens transcribes audio locally, checks for likely duplicate reports, retrieves source-cited guidance from its emergency-document corpus, and recommends an urgency level and response team. A React dashboard presents incidents and evidence for human review; FastAPI, Ollama, and SQLite power the local processing and storage, while n8n handles report and alert workflows. CrisisLens supports operator decisions—it does not dispatch responders or contact emergency services.

## Requirements

- Python 3.12 and pip
- Node.js LTS and npm
- Ollama
- The eight PDF files in `corpus/` (included)
- n8n for the webhook, SLA, and surge workflows

Model weights, training datasets, databases, virtual environments, and caches are not stored in Git. Hugging Face and Whisper weights download locally on first use. The default LLM is `llama3.2:latest`; no hosted LLM key is required.

## Install

Run from the repository root.

**Windows PowerShell:**

```powershell
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install --upgrade pip
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**Linux/macOS:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

Install Ollama separately and download the LLM:

```bash
ollama pull llama3.2:latest
```

The default settings are in `.env.example`. Keep credentials and local overrides in `.env`; do not commit it.

## Build the RAG index

The source PDFs are included; generated indexes are not. From the repository root:

```powershell
& '.\.venv\Scripts\python.exe' -m src.rag build structure
```

On Linux/macOS, use `python -m src.rag build structure` inside the active virtual environment. This creates `models/rag_structure/` and downloads the multilingual E5 embeddings model. The cross-encoder reranker may also download on first use.

## Run

Start Ollama first. Run the API and frontend in separate terminals.

**Terminal 1 — API, Windows PowerShell:**

```powershell
& '.\.venv\Scripts\python.exe' -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

On Linux/macOS, use `python -m uvicorn src.api:app --host 127.0.0.1 --port 8000`.

**Terminal 2 — React frontend:**

```bash
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>. API health: <http://127.0.0.1:8000/health>. API docs: <http://127.0.0.1:8000/docs>.

The report form routes through n8n by default. To test direct API submission, switch off **Send through n8n alert workflow** in the form.

### n8n workflows

Install and start n8n locally (non-Docker):

```bash
npm install --global n8n
n8n start
```

Open <http://localhost:5678>, import the JSON workflows from `n8n/workflows/`, configure SMTP credentials for their email nodes, then activate them. See [`n8n/README.md`](n8n/README.md) for setup details.

- `crisislens_report_workflow.json`: report webhook, API forwarding, and qualifying email alerts.
- `crisislens_sla_workflow.json`: overdue-review checks every five minutes.
- `crisislens_surge_workflow.json`: activity-surge checks every ten minutes.

SMTP credentials are configured in n8n, not in this repository. Mailpit can be used to capture test emails locally. To display its inbox in React, set `MAILPIT_ENABLED=1` and `MAILPIT_URL` in the backend `.env`.

### Streamlit interface

The Streamlit interface is an alternative to React. With the API running:

```powershell
& '.\.venv\Scripts\python.exe' -m streamlit run app/dashboard.py
```

Open <http://localhost:8501>. On Linux/macOS, use `python -m streamlit run app/dashboard.py` in the active virtual environment.

## Local models and datasets

- **LLM:** downloaded with `ollama pull llama3.2:latest`.
- **RAG embeddings/reranker:** downloaded to the local model cache on first use; the RAG index is built with the command above.
- **Audio:** faster-whisper downloads the configured model (default `small`) on first transcription.
- **Image damage classifier:** weights are expected in `models/image_clf/` and are not included. Without them, photos are stored and can be checked for visual duplicates, but the damage-classification hint is unavailable. `src/train_image.py` trains the classifier when CrisisMMD has been obtained and prepared.
- **Text classifier:** optional weights are selected by `TEXT_MODEL`; the pipeline continues without the hint if those weights are absent.
- **Training data:** HumAID and CrisisMMD are not included. Defaults are `data/humaid/` and `data/crisismmd/`; set `HUMAID_DIR` or `CRISISMMD_DIR` in `.env` to use other paths. Obtain datasets separately and follow their access/licensing terms.

The default Ollama model is text-only. It does not receive raw image pixels; the image classifier supplies an advisory hint when its weights are present.

## Tests and build checks

From the repository root:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -q
& '.\.venv\Scripts\python.exe' -m py_compile src\api.py src\frontend_api.py src\upload_validation.py
```

RAG evaluation (requires locally generated indexes):

```powershell
& '.\.venv\Scripts\python.exe' evaluation\verify_gold_match.py
& '.\.venv\Scripts\python.exe' evaluation\eval_rag_all.py
```

From `frontend/`:

```bash
npm run typecheck
npm run build
```

The API tests stub model inference and use isolated SQLite data; they test software contracts, not model accuracy. The RAG benchmark uses 16 source/keyword-matched queries, not expert relevance judgments.

## Security

The API has no user authentication or role-based access control. CORS is not authentication. Keep services on a trusted machine/network; do not expose them publicly without adding authentication, authorization, TLS, rate limiting, and deployment-specific secret management. Reports and original media are stored in SQLite. Configured SMTP workflows may send report details to recipients.
