"""Real Pathway v0.35.0 live streaming RAG server (optional `[live]` dependency).

Install native Pathway with LLM xpack on macOS arm64 / Linux via:
    pip install -e ".[live]"
and run:
    python -m pathway_rag.pathway_server
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pathway_rag.config import load_settings
from pathway_rag.files import resolve_watched_file


def _ollama_model_id(name: str) -> str:
    cleaned = name.strip()
    return cleaned if cleaned.startswith("ollama/") else f"ollama/{cleaned}"


def main() -> int:
    try:
        import pathway as pw
        from pathway.stdlib.indexing.nearest_neighbors import BruteForceKnnFactory
        from pathway.xpacks.llm import embedders, llms, parsers, splitters
        from pathway.xpacks.llm.document_store import DocumentStore
        from pathway.xpacks.llm.question_answering import BaseRAGQuestionAnswerer
    except ImportError:
        print(
            "Pathway LLM xpack is not installed in this venv. Install with:\n"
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
        object_pattern="*.md",
    )

    # pw.io.fs.read follows symlinks and reads dotfiles, so drop unsafe rows before anything is embedded
    @pw.udf
    def is_safe(path: str) -> bool:
        return resolve_watched_file(Path(path), settings.watch_dir) is not None

    docs = docs.filter(is_safe(pw.unwrap(pw.this._metadata["path"].as_str())))

    if settings.provider == "openai":
        if not settings.openai_api_key:
            print("Error: OPENAI_API_KEY must be set in .env or environment when PATHWAY_PROVIDER=openai.", file=sys.stderr)
            return 1
        embedder = embedders.OpenAIEmbedder(
            model=settings.embed_model,
            api_key=settings.openai_api_key,
        )
        chat_model = llms.OpenAIChat(
            model=settings.chat_model,
            api_key=settings.openai_api_key,
        )
    else:
        # Pathway v0.35.0 OpenAIEmbedder does not forward base_url to AsyncOpenAI;
        # use LiteLLMEmbedder + LiteLLMChat for local Ollama endpoints.
        embedder = embedders.LiteLLMEmbedder(
            model=_ollama_model_id(settings.embed_model),
            api_base=settings.ollama_base_url,
        )
        chat_model = llms.LiteLLMChat(
            model=_ollama_model_id(settings.chat_model),
            api_base=settings.ollama_base_url,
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
