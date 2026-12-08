# BailBrief – Judgment Explainer

BailBrief explains Indian bail judgments using the 1,200-case IndianBailJudgments-1200 dataset. Search with a question or case ID, or upload an original dataset PDF to identify its case. The web interface shows the answer and its dataset citations.

## Run locally

Use Python 3.11. Run the build and web app from the project root in a Linux environment, including Ubuntu WSL on Windows.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m bailbrief.deployment
test -f .env || cp .env.example .env
python -m flask --app bailbrief.api run
```

Open `http://127.0.0.1:5000/` and try **Why was bail rejected in case 245?** The first build downloads and validates the source dataset, builds the index, and creates fingerprints for the original PDFs. Add your Groq free-tier key as `GROQ_API_KEY` in the local `.env` for generated explanations. Without a key, BailBrief returns labeled, verified dataset excerpts.

## Deploy to Render

Sign in with GitHub and authorize Render to access `Rakshitha-JR/BailBrief-App`. Open the deploy link, confirm **Free**, and enter your Groq free-tier key as `GROQ_API_KEY` in Render. Apply the Blueprint. The configuration uses Python 3.11, one Gunicorn worker, a single lazy CPU embedding session, and `/health` for health checks. [Deploy to Render](https://render.com/deploy?repo=https://github.com/Rakshitha-JR/BailBrief-App) · [Render free plan](https://render.com/docs/free) · [Groq API keys](https://console.groq.com/keys)

The build pipeline fetches pinned, checksummed publisher files and prepares the anonymized runtime index. The raw dataset and PDF archive are temporary build inputs. Each deploy includes the SQLite and Chroma indexes, embedding model, and PDF fingerprints, so the service can restart on Render’s ephemeral filesystem.

Open the `.onrender.com` URL from the dashboard when the deploy is live. Try a case ID, a question that supplies a court and date, and an original dataset PDF to check all three lookup paths.

## API

| Endpoint | Request | Result |
| --- | --- | --- |
| `POST /api/answer` | JSON with a `question` and an optional four-digit `case_id` | A verified explanation and citations, or an explicit refusal, missing case, unavailable evidence, or temporary error |
| `POST /api/pdf` | One original dataset PDF in the multipart `pdf` field, up to 1 MiB | The matching case ID, or clarification when several records share a PDF |
| `GET /health` | None | Service health |

PDF lookup compares file fingerprints and uses the anonymized dataset for answers. Renamed copies of an original PDF work. Modified files and PDFs outside the dataset are declined. The service keeps no persistent copy of uploads.

## Data and attribution

The original JSON and CSV in `data/` contain 1,200 unique case IDs. The implementation plan uses the JSON as typed input and the CSV to cross-check the fields and IDs. The local `data/` directory, generated `artifacts/`, logs and `.env` are Git-ignored. Only verified anonymized artifacts are intended for deployment. [Verified dataset schema](docs/problemStatement.md#verified-schema)

IndianBailJudgments-1200 is attributed to Sneha Deshmukh and Prathmesh Kamble under CC BY 4.0. [Hugging Face dataset](https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200)

## Build judgment chunks

Use the same Python environment as the local setup. Run ingestion when the verified cleaned dataset needs to be rebuilt, then run the chunker.

```sh
python -m bailbrief.ingestion
python -m bailbrief.chunking
```

The chunker caches the pinned BGE tokenizer JSON in `artifacts/tokenizers/` on its first run. It writes `chunks.jsonl` and `chunking_report.json` under `artifacts/staging/`. Each chunk’s `text` is the formatted embedding input. Each source span gives a field, a zero-based list item index where applicable, and half-open character offsets into the cleaned value. [Chunking strategy](docs/chunking_strategy.md)

## Build and verify the local index

From the project root in the Python 3.11 environment, run `python -m bailbrief.build_index`. The first run caches the pinned BGE files in `artifacts/models/`. The verified Chroma collection, SQLite catalog and manifest are published together to `artifacts/bundle/`.

An unchanged, verified bundle is reused on repeat runs. Use `python -m bailbrief.build_index --verify` to reopen a temporary copy of both stores and run the sample cosine search. The manifest records build times and peak worker memory on the machine that ran the build. [Embedding strategy](docs/embedding_strategy.md)

## Query the local index

Run `python -m bailbrief.retrieval "Explain case 245"` for an exact lookup, or `python -m bailbrief.retrieval "Explain the Delhi High Court bail decision dated 2023-09-06"` for a semantic lookup. Results include ranked evidence, citation metadata and retrieval time. Similarity scores are available on semantic results. The CLI accepts educational questions and uses the saved anonymized index locally. [Retrieval strategy](docs/retrieval_strategy.md)

## Generate a local explanation

With a verified index bundle in place, set `GROQ_API_KEY` in your local `.env` and run:

```sh
python -m bailbrief.generation "Why was bail rejected in case 245?"
```

The CLI returns JSON with verified case references and citations. It uses Groq’s `openai/gpt-oss-20b` by default, and checks evidence and citations locally before returning an explanation. [Generation strategy](docs/generation_strategy.md)

## Project documents

- [Original requirements](docs/problemStatement.txt) and [detailed requirements](docs/problemStatement.md)
- [Architecture](docs/architecture.md) and [implementation phases](docs/implementation.md)
- [Edge-case test plan](docs/edgecases.md)
