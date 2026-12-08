# BailBrief – Judgment Explainer

BailBrief is a planned educational app for understanding Indian bail judgments in simple English. The local app serves a static landing page and health endpoint. Offline cleaning and chunking prepare evidence for the retrieval, generation and interactive 3D phases. [Implementation plan](docs/implementation.md)

## Run locally

Use Python 3.11. From the project root in Windows PowerShell, run these commands. The starter runs without a Groq key.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app bailbrief.api run
```

Open `http://127.0.0.1:5000/` for the landing page or `http://127.0.0.1:5000/health` to check that Flask is running. The health response is `{"status":"ok"}`. For development dependencies, install `requirements-dev.txt` in the same virtual environment.

Copy `.env.example` to `.env` when you need local overrides. `BAILBRIEF_LOG_LEVEL` controls logging in the starter. Keep credentials in your local `.env` or deployment environment variables.

## Deploy to Render

Sign in with GitHub and authorize Render to access `Rakshitha-JR/BailBrief-App`. Open the deploy link, review the **Free** instance type, and apply the Blueprint. The configuration uses Python 3.11, one Gunicorn worker, and `/health` for health checks. [Deploy to Render](https://render.com/deploy?repo=https://github.com/Rakshitha-JR/BailBrief-App) · [Render free plan](https://render.com/docs/free)

Open the `.onrender.com` URL from the Render dashboard when the deploy is live. The web service serves the landing page and health check. The judgment explanation workflow currently runs locally through the CLI and uses the local index and a Groq key.

## Data and attribution

The original JSON and CSV in `data/` contain 1,200 unique case IDs. The implementation plan uses the JSON as typed input and the CSV to cross-check the fields and IDs. The local `data/` directory, generated `artifacts/`, logs and `.env` are Git-ignored. Only verified anonymized artifacts are intended for deployment. [Verified dataset schema](docs/problemStatement.md#verified-schema)

IndianBailJudgments-1200 is attributed to Sneha Deshmukh and Prathmesh Kamble under CC BY 4.0. [Hugging Face dataset](https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200)

## Build judgment chunks

Use the same Python environment as the local setup. Run ingestion when the verified cleaned dataset needs to be rebuilt, then run the chunker.

```powershell
.\.venv\Scripts\python.exe -m bailbrief.ingestion
.\.venv\Scripts\python.exe -m bailbrief.chunking
```

The chunker caches the pinned BGE tokenizer JSON in `artifacts/tokenizers/` on its first run. It writes `chunks.jsonl` and `chunking_report.json` under `artifacts/staging/`. Each chunk’s `text` is the formatted embedding input. Each source span gives a field, a zero-based list item index where applicable, and half-open character offsets into the cleaned value. [Chunking strategy](docs/chunking_strategy.md)

## Build and verify the local index

From the project root in the Python 3.11 environment, run `python -m bailbrief.build_index`. The first run caches the pinned BGE files in `artifacts/models/`. The verified Chroma collection, SQLite catalog and manifest are published together to `artifacts/bundle/`.

An unchanged, verified bundle is reused on repeat runs. Use `python -m bailbrief.build_index --verify` to reopen a temporary copy of both stores and run the sample cosine search. The manifest records build times and peak worker memory on the machine that ran the build. [Embedding strategy](docs/embedding_strategy.md)

## Query the local index

Run `python -m bailbrief.retrieval "Explain case 245"` for an exact lookup, or `python -m bailbrief.retrieval "Explain the Delhi High Court bail decision dated 2023-09-06"` for a semantic lookup. Results include ranked evidence, citation metadata and retrieval time. Similarity scores are available on semantic results. The CLI accepts educational questions and uses the saved anonymized index locally. [Retrieval strategy](docs/retrieval_strategy.md)

## Generate a local explanation

With a verified index bundle in place, set `GROQ_API_KEY` in your local `.env` and run:

```powershell
python -m bailbrief.generation "Why was bail rejected in case 245?"
```

The CLI returns JSON with verified case references and citations. It uses Groq’s `openai/gpt-oss-20b` by default, and checks evidence and citations locally before returning an explanation. [Generation strategy](docs/generation_strategy.md)

## Project documents

- [Original requirements](docs/problemStatement.txt) and [detailed requirements](docs/problemStatement.md)
- [Architecture](docs/architecture.md) and [implementation phases](docs/implementation.md)
- [Edge-case test plan](docs/edgecases.md)
