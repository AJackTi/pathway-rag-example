"""Command-line interface for pathway-rag-example."""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from pathway_rag.client import PathwayAPIError, PathwayClient
from pathway_rag.config import ConfigError, Settings, load_settings
from pathway_rag.files import UnsafePathError, scan_watch_dir
from pathway_rag.live_mock_server import LiveMockPathwayServer


def _preview(text: str, limit: int = 120) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "..."


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pathway-rag",
        description="CLI for Pathway v0.35.0 Real-Time Streaming & Incremental Live-Indexing RAG.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stats", help="Inspect live index file_count and timestamps via /v1/statistics.")

    p_inputs = sub.add_parser(
        "inputs",
        aliases=["list-documents"],
        help="List tracked files in the live index via POST /v2/list_documents.",
    )
    p_inputs.add_argument("--filter", dest="metadata_filter", type=str, default=None)

    p_ret = sub.add_parser("retrieve", help="Run live similarity search via /v1/retrieve.")
    p_ret.add_argument("query", type=str)
    p_ret.add_argument("--k", type=int, default=3)
    p_ret.add_argument("--glob", type=str, default=None)

    p_ask = sub.add_parser("ask", help="Query live RAG answer via /v2/answer.")
    p_ask.add_argument("prompt", type=str)
    p_ask.add_argument("--no-context", action="store_true")

    p_demo = sub.add_parser(
        "demo-offline",
        help="Run 6-step live create/modify/delete incremental indexing demo offline.",
    )
    p_demo.add_argument("--watch-dir", type=Path, default=None)
    return parser


def _run_demo_offline(source_dir: Path) -> int:
    validated_files = scan_watch_dir(source_dir)
    base_resolved = source_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="pathway-live-demo-") as tmp:
        live_dir = Path(tmp) / "live_docs"
        live_dir.mkdir(parents=True, exist_ok=True)
        for src_file in validated_files:
            rel = src_file.relative_to(base_resolved)
            dest = live_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dest)

        with LiveMockPathwayServer(watch_dir=live_dir, poll_interval=0.05) as srv:
            with PathwayClient(Settings(base_url=srv.base_url)) as client:
                s0 = client.statistics()
                print(f"[1/6] Live Index Started ({srv.base_url}) -> file_count={s0.file_count}, last_indexed={s0.last_indexed}")

                inc_hits = client.retrieve("INC-701 egress spike", k=2)
                inc_preview = _preview(inc_hits[0].text, 90) if inc_hits else "(no matching chunk)"
                print(f"[2/6] Baseline Retrieve ('INC-701') -> {len(inc_hits)} hit(s): {inc_preview}")
                before_flash = client.retrieve("FLASH-999", k=2)
                print(f"      Query 'FLASH-999' before file drop -> {len(before_flash)} hit(s)")

                flash_file = live_dir / "flash_outage.md"
                flash_file.write_text(
                    "# Meridian Cloud — Live Flash Outage\n"
                    "- **`FLASH-999`:** Status **INVESTIGATING** elevated packet drops in `eu-west-1`.\n",
                    encoding="utf-8",
                )
                srv.sync_now()
                s1 = client.statistics()
                after_drop = client.retrieve("FLASH-999", k=2)
                drop_preview = _preview(after_drop[0].text, 90) if after_drop else "(none)"
                print(f"[3/6] Dropped NEW file live (ZERO restart) -> file_count={s1.file_count} | hit={drop_preview}")

                flash_file.write_text(
                    "# Meridian Cloud — Live Flash Outage\n"
                    "- **`FLASH-999`:** Status **RESOLVED** after automatic BGP reroute.\n",
                    encoding="utf-8",
                )
                srv.sync_now()
                ans_mod = client.answer("What is the current status of FLASH-999?", return_context_docs=True)
                print(f"[4/6] Modified file live -> /v2/answer reflects immediately: {_preview(ans_mod.response, 95)}")

                comp = client.retrieve("SOC2-LIVE EU-CENTRAL-1", k=2, filepath_globpattern="*compliance*")
                comp_src = comp[0].metadata.get("path") if comp else "none"
                print(f"[5/6] Filtered Retrieve (glob='*compliance*') -> {len(comp)} hit(s) from {comp_src}")

                flash_file.unlink()
                srv.sync_now()
                s2 = client.statistics()
                after_del = client.retrieve("FLASH-999", k=2)
                print(f"[6/6] Deleted file live -> evicted cleanly (file_count={s2.file_count}, FLASH-999 hits={len(after_del)})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
        if args.command == "demo-offline":
            return _run_demo_offline(args.watch_dir or settings.watch_dir)

        with PathwayClient(settings) as client:
            if args.command == "stats":
                s = client.statistics()
                print(f"file_count={s.file_count} last_modified={s.last_modified} last_indexed={s.last_indexed}")
                return 0
            if args.command in {"inputs", "list-documents"}:
                for item in client.list_documents(metadata_filter=args.metadata_filter):
                    print(f"- {item.get('path')} (modified_at={item.get('modified_at')})")
                return 0
            if args.command == "retrieve":
                hits = client.retrieve(args.query, k=args.k, filepath_globpattern=args.glob)
                for idx, h in enumerate(hits, start=1):
                    print(f"[{idx}] {h.metadata.get('path', 'unknown')} (dist={h.dist:.3f}): {_preview(h.text, 140)}")
                return 0
            if args.command == "ask":
                res = client.answer(args.prompt, return_context_docs=not args.no_context)
                print(res.response)
                if res.context_docs:
                    print("Context docs:")
                    for c in res.context_docs:
                        meta = c.get("metadata") if isinstance(c.get("metadata"), dict) else {}
                        print(f"- {meta.get('path', 'unknown')}: {_preview(str(c.get('text') or ''), 100)}")
                return 0
    except (ConfigError, UnsafePathError, PathwayAPIError, FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
