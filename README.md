> 🌐 **Language:** **English** | [Tiếng Việt](README.vi.md)

# Pathway v0.35.0 Real-Time Streaming RAG Example (`pathway-rag-example`)

> **Project #5 / 9 in the hands-on RAG Mastery Series (one standalone repo per framework):**
> Master **Real-Time Streaming & Live Incremental RAG** with **Pathway v0.35.0** — unlike batch RAG pipelines that go stale until you manually re-run `ingest`, Pathway continuously watches your document sources and incrementally updates its Rust differential dataflow index in milliseconds whenever files are **created, edited, or deleted**. Runs natively on macOS Apple Silicon (`pathway==0.35.0` arm64 wheel) or via 1 Docker container, and ships with a **zero-bloat offline live-sync demo (`make demo-offline`)**.

```text
data/live_docs/*.md  (Watched continuously — CREATE / MODIFY / DELETE)
   │
   ▼  pw.io.fs.read(..., mode="streaming", with_metadata=True)
┌─────────────────────────────────────────────────────────────────────────┐
│ Pathway Differential Dataflow Live Index (In-Memory + Disk UDF Cache)   │
│  • POST /v1/statistics      -> file_count, last_modified, last_indexed  │
│  • POST /v2/list_documents  -> live list of indexed document metadata   │
│  • POST /v1/retrieve        -> top-K retrieval + filepath_globpattern   │
│  • POST /v2/answer          -> live RAG answer + return_context_docs    │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Five Core Streaming RAG Concepts You Will Master

1. **Zero-Downtime Incremental Indexing:** Drop a new file into the watched folder and retrieve it immediately without restarting the server or re-embedding unchanged documents.
2. **Live Modification & Eviction:** Edit an active incident status (`INVESTIGATING` → `RESOLVED`) or delete an expired policy — stale chunks are updated or evicted automatically so the LLM never cites deleted facts.
3. **Real-Time Index Observability (`/v1/statistics` & `/v2/list_documents`):** Monitor `file_count`, `last_modified`, `last_indexed` and the list of indexed files programmatically to verify freshness SLAs.
4. **Glob & Metadata Filtered Retrieval (`/v1/retrieve`):** Scope searches dynamically with `filepath_globpattern` (e.g., `*compliance*`) without maintaining separate vector collections.
5. **Native Apple Silicon + Docker Portability:** Run real `pathway==0.35.0` natively on macOS arm64 (`make setup-live && make serve-live`) or in Docker (`make up`), paired with local Ollama (`qwen2.5:3b` + `nomic-embed-text`) or OpenAI.

---

## 2. Try Live Incremental Indexing in 5 Seconds (Offline — Zero Installs)

```bash
# 1. Create a minimal .venv (httpx + python-dotenv only)
make setup

# 2. Watch live CREATE -> MODIFY -> GLOB FILTER -> DELETE happen in real time!
make demo-offline
```

`make demo-offline` copies `data/live_docs/` into a temporary watched folder, launches a loopback `127.0.0.1` live-sync Pathway simulator, drops `flash_outage.md` (`FLASH-999`) live, edits it from `INVESTIGATING` to `RESOLVED`, filters by `*compliance*`, deletes the file, and proves `FLASH-999` is evicted cleanly.

---

## 3. Running Real Pathway v0.35.0 Live Server

### Option A: Native on macOS Apple Silicon / Linux *(fastest, zero Docker)*
```bash
cp .env.example .env
make setup-live          # installs native pathway==0.35.0 wheel
ollama serve             # ensure qwen2.5:3b & nomic-embed-text are pulled
make serve-live          # starts Pathway v0.35.0 on http://127.0.0.1:8000
```

### Option B: Single-Container Docker Compose (`127.0.0.1:8000`)
*(When using the default `PATHWAY_PROVIDER=ollama`, start `ollama serve` on your host first so Docker reaches it via `host.docker.internal:11434`. The container uses `DOCKER_OLLAMA_BASE_URL`; `OLLAMA_BASE_URL` is for native runs. On Linux, Ollama listens on `127.0.0.1` only, so also start it with `OLLAMA_HOST` set to your Docker bridge address, usually `172.17.0.1`.)*
```bash
cp .env.example .env
make up
```

### Using OpenAI instead
Set `PATHWAY_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`. Leave `PATHWAY_CHAT_MODEL` and `PATHWAY_EMBED_MODEL` blank to use `gpt-4o-mini` and `text-embedding-3-small`.

### Five Hands-on Live CLI Labs (in a second terminal)
```bash
# Lab 1: Inspect live index freshness & tracked files
make stats
make inputs

# Lab 2: Retrieve from Meridian Cloud live feeds
.venv/bin/python -m pathway_rag retrieve "INC-701 egress spike" --k 3

# Lab 3: Filter retrieval by filepath_globpattern
.venv/bin/python -m pathway_rag retrieve "SOC2-LIVE" --glob "*compliance*" --k 2

# Lab 4: Ask a grounded live RAG question via /v2/answer
.venv/bin/python -m pathway_rag ask "What is the ALERT-FIN-01 budget threshold?"

# Lab 5: Drop a new file into data/live_docs/ while the server stays running, then query immediately!
echo -e "# Live Flash\nFLASH-888 status ACTIVE." > data/live_docs/test_flash.md
sleep 1
.venv/bin/python -m pathway_rag retrieve "FLASH-888" --k 2
rm data/live_docs/test_flash.md
```

---

## 4. Testing & Security Practices

```bash
make test
```

* `Dockerfile` uses non-root `USER pathway` pinned to `python:3.12-slim` + `pathway==0.35.0`; `docker-compose.yml` publishes strictly to **`127.0.0.1:8000:8000`**.
* The real server and the offline simulator share one file check (`src/pathway_rag/files.py`): only `.md` files inside the watched directory are indexed. Dotfiles are skipped, and so are symlinks that are circular or point outside, with a warning. In the real server, Pathway reads those files first and the check drops them before anything is embedded or indexed.
* `make setup` installs hash-pinned dependencies from `requirements.lock` (refresh with `make lock`). `make setup-live` pins `pathway==0.35.0` but not its transitive dependencies.
* Zero secrets in tracked files; `PathwayAPIError` redacts Bearer tokens (`[REDACTED]`).

---

## 5. Official References & Series Navigation

* **Official Pathway Repository:** [pathwaycom/pathway](https://github.com/pathwaycom/pathway)
* **Official Pathway LLM App Templates:** [pathwaycom/llm-app](https://github.com/pathwaycom/llm-app)
* **Previous (#4/9):** [anythingllm-rag-example](https://github.com/AJackTi/anythingllm-rag-example) · **Next (#6/9):** [privategpt-rag-example](https://github.com/AJackTi/privategpt-rag-example)

## License

[MIT](LICENSE)
