"""Real Pathway v0.35.0 live streaming RAG server (optional `[live]` dependency).

Install native Pathway on macOS arm64 / Linux via:
    pip install -e ".[live]"
and run:
    python -m pathway_rag.pathway_server
"""

from __future__ import annotations

import os
import sys

from pathway_rag.config import load_settings


def main() -> int:
    try:
        import pathway as pw
        from pathway.xpacks.llm import embedders, llms, parsers, splitters
        from pathway.xpacks.llm.document_store import DocumentStore
        from pathway.xpacks.llm.question_answering import BaseRAGQuestionAnswerer
        from pathway.stdlib.indexing.nearest_neighbors import BruteForceKnnFactory
    except ImportError:
        print(
            "Pathway is not installed in this venv. Install the optional native wheel with:\n"
            "  .venv/bin/pip install -e '.[live]'\n"
            "Or run `make demo-offline` to explore live streaming RAG without extra installs.",
            file=sys.stderr,
        )
        return 1

    settings = load_settings()
    host = os.getenv("PATHWAY_HOST", "127.0.0.1")
    port = int(os.getenv("PATHWAY_PORT", "8000"))

    docs = pw.io.fs.read(
        str(settings.watch_dir),
        format="binary",
        mode="streaming",
        with_metadata=True,
    )

    if settings.provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            print("Error: OPENAI_API_KEY must be set when PATHWAY_PROVIDER=openai.", file=sys.stderr)
            return 1
        embedder = embedders.OpenAIEmbedder(model=settings.embed_model)
        chat_model = llms.OpenAIChat(model=settings.chat_model)
    else:
        base_v1 = settings.ollama_base_url.rstrip("/") + "/v1"
        embedder = embedders.OpenAIEmbedder(
            model=settings.embed_model,
            base_url=base_v1,
            api_key="ollama",
        )
        chat_model = llms.OpenAIChat(
            model=settings.chat_model,
            base_url=base_v1,
            api_key="ollama",
        )

    store = DocumentStore(
        docs=docs,
        retriever_factory=BruteForceKnnFactory(embedder=embedder),
        parser=parsers.Utf8Parser(),
        splitter=splitters.TokenCountSplitter(min_tokens=40, max_tokens=200),
    )
    app = BaseRAGQuestionAnswerer(
        llm=chat_model,
        indexer=store,
        search_topk=4,
    )
    app.build_server(host=host, port=port)
    print(f"Pathway v0.35.0 live streaming RAG listening on http://{host}:{port} watching {settings.watch_dir}")
    app.run_server(with_cache=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
