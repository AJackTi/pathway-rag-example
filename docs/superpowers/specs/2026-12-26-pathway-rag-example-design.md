# Design Document: `pathway-rag-example` (Project #5 of 8)

- **Date:** 2026-12-26
- **Local Directory:** `<RAG-root>/pathway-rag-example`
- **GitHub Repo:** `https://github.com/AJackTi/pathway-rag-example` (public, standalone)
- **Upstream Baseline:** `pathwaycom/pathway@v0.35.0` (`VectorStoreServer` & `BaseRAGQuestionAnswerer` / `RAGClient`)

## Intent & Core RAG Concepts
Teaches **Real-Time Streaming & Incremental Live-Indexing RAG** with Pathway:
1. **Continuous File Watching (`pw.io.fs.read(..., mode="streaming")`):** Adding, editing, or deleting a document updates the live index automatically with zero server restart or batch re-ingestion.
2. **Differential Index Observability (`/v1/statistics`, `/v1/inputs`, `/v2/list_documents`):** Inspecting `file_count`, `last_modified`, `last_indexed`, and tracked file metadata in real time.
3. **Filtered Live Retrieval (`/v1/retrieve`):** Querying top-K chunks with `filepath_globpattern` and `metadata_filter` plus distance scoring (`dist`).
4. **Live RAG Answering (`/v2/answer`):** Generating grounded answers with `return_context_docs=true` reflecting the latest file state on disk.
5. **Native Apple Silicon + Docker Portability:** Real `pathway==0.35.0` server script (`pathway_server.py`) runs natively on macOS arm64 (`pip install -e ".[live]"`) or in a single non-root Docker container bound to `127.0.0.1:8000:8000`, paired with a zero-bloat filesystem-watching loopback demo (`make demo-offline`).
