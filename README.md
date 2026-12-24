# Ask Your Documents (RAG)

Ask a question about a PDF and get an answer with a link to the exact page. If the document does not contain
the answer, the app says so. This technique is called retrieval-augmented generation (RAG).

Built with Python, FastAPI, PostgreSQL with pgvector, and plain JavaScript.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com). A local database is started for
you.

```bash
git clone https://github.com/kondetisidhartha/ask-your-documents
cd ask-your-documents
uv sync
ollama pull llama3.2:3b
uv run python -m app.setup
uv run uvicorn app.main:app --port 8002
```

Start Ollama with `ollama serve` if it is not running yet. Then open <http://localhost:8002>.

To use an online model or database, copy `.env.example` to `.env` and fill it in. Never commit `.env`.

## How it works

1. The text of each page is split into short passages.
2. A small model inside the app turns every passage into numbers that stand for its meaning.
3. PostgreSQL finds the five passages that fit a question best, by meaning and by words.
4. A language model answers with these passages only, and names them.
5. Python checks the sources and numbers before the answer is shown.

## Put it online

The app runs on [Vercel](https://vercel.com) with a free [Neon](https://neon.com) database and a free
[Groq](https://console.groq.com) key.

1. Put `DATABASE_URL`, `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` into `.env`.
2. Run `uv run python -m app.setup --answers` once. It creates the tables, loads the samples and saves the
   answers to the example questions.
3. Import the repository in Vercel and add the same four settings there.

## Tests

```bash
uv run pytest
uv run python -m evals.run
```

The tests use a real database and a fake language model. The evaluation measures the search and the answers
with real models, and its results are shown on the page. Add `--search` to measure only the search.

## Folders

```
app/documents/   Reading, splitting and storing PDFs
app/search/      Finding passages by meaning and by words
app/answers/     Writing and checking answers
app/static/      The page
evals/           Test questions and measurements
samples/         The invented sample documents
```

The search model is [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT license), in the
[ONNX version by Xenova](https://huggingface.co/Xenova/bge-small-en-v1.5).
