"""Loopback-only (127.0.0.1) live filesystem-watching Pathway v0.35.0 simulator."""

from __future__ import annotations

import fnmatch
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pathway_rag.files import UnsafePathError, scan_watch_dir

_TOKEN_RE = re.compile(r"[\w]+(?:[.-][\w]+)*", re.UNICODE)
# Subset of the routes that BaseRAGQuestionAnswerer.build_server registers in Pathway v0.35.0
_ENDPOINTS = frozenset({"/v1/statistics", "/v2/list_documents", "/v1/retrieve", "/v2/answer"})
_MAX_REQUEST_BYTES = 5 * 1024 * 1024
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "what", "when", "where", "who", "how", "why", "can", "does", "did", "have",
        "has", "had", "not", "but", "you", "your", "our", "all", "any", "into",
        "is", "of", "in", "on", "to", "at", "by", "an", "be", "or", "it", "as",
        "current",
    }
)


def _tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in _TOKEN_RE.findall(text)
        if len(t) >= 2 and t.lower() not in _STOPWORDS
    }


class _LiveIndexState:
    """In-memory incremental index synchronized continuously against a watched folder."""

    def __init__(self, watch_dir: Path) -> None:
        self.watch_dir = watch_dir.resolve()
        self.lock = threading.Lock()
        self._sync_lock = threading.Lock()
        # rel_path -> {"mtime_ns": int, "size": int, "modified_at": int, "seen_at": int, "chunks": list[dict]}
        self.files: dict[str, dict[str, Any]] = {}
        self.last_modified: int | None = None
        self.last_indexed: int | None = None

    def sync_now(self) -> dict[str, int]:
        """Incrementally add, update, or evict files whose disk state changed (serialized)."""
        with self._sync_lock:
            current_paths = scan_watch_dir(self.watch_dir)
            disk_map: dict[str, tuple[Path, int, int]] = {}
            for p in current_paths:
                rel = str(p.relative_to(self.watch_dir)).replace("\\", "/")
                try:
                    st = p.stat()
                except FileNotFoundError:
                    continue
                disk_map[rel] = (p, st.st_mtime_ns, st.st_size)

            now_ts = int(time.time())
            added = updated = deleted = 0

            with self.lock:
                # 1. Evict deleted files immediately
                for rel in list(self.files.keys()):
                    if rel not in disk_map:
                        del self.files[rel]
                        deleted += 1

                # 2. Index new or modified files only (incremental diff)
                for rel, (path, mtime_ns, size) in disk_map.items():
                    prev = self.files.get(rel)
                    if prev is not None and prev["mtime_ns"] == mtime_ns and prev["size"] == size:
                        continue
                    try:
                        text = path.read_text(encoding="utf-8", errors="replace").strip()
                    except FileNotFoundError:
                        continue
                    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
                    chunks = [
                        {
                            "text": para,
                            "metadata": {
                                "path": rel,
                                "modified_at": int(mtime_ns // 1_000_000_000),
                                "seen_at": now_ts,
                                "chunk_index": idx,
                            },
                        }
                        for idx, para in enumerate(paras, start=1)
                    ]
                    self.files[rel] = {
                        "mtime_ns": mtime_ns,
                        "size": size,
                        "modified_at": int(mtime_ns // 1_000_000_000),
                        "seen_at": now_ts,
                        "chunks": chunks,
                    }
                    if prev is None:
                        added += 1
                    else:
                        updated += 1

                if added or updated or deleted:
                    self.last_indexed = now_ts
                    mtimes = [entry["modified_at"] for entry in self.files.values()]
                    self.last_modified = max(mtimes) if mtimes else None

            return {"added": added, "updated": updated, "deleted": deleted}

    @staticmethod
    def _matches_glob(rel_path: str, pattern: str | None) -> bool:
        if not pattern:
            return True
        return fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(Path(rel_path).name, pattern)

    def statistics(self) -> dict[str, Any]:
        with self.lock:
            matched = list(self.files.values())
            if not matched:
                return {"file_count": 0, "last_modified": None, "last_indexed": None}
            return {
                "file_count": len(matched),
                "last_modified": max(e["modified_at"] for e in matched),
                "last_indexed": self.last_indexed or max(e["seen_at"] for e in matched),
            }

    def list_documents(self, filepath_globpattern: str | None = None, *, return_status: bool = False) -> list[dict[str, Any]]:
        with self.lock:
            out: list[dict[str, Any]] = []
            for rel, entry in sorted(self.files.items()):
                if not self._matches_glob(rel, filepath_globpattern):
                    continue
                item: dict[str, Any] = {
                    "path": rel,
                    "modified_at": entry["modified_at"],
                    "seen_at": entry["seen_at"],
                }
                if return_status:
                    item["_indexing_status"] = "INDEXED"
                out.append(item)
            return out

    def retrieve(
        self,
        query: str,
        k: int = 3,
        filepath_globpattern: str | None = None,
    ) -> list[dict[str, Any]]:
        q_toks = _tokens(query)
        with self.lock:
            candidates = [
                chunk
                for rel, entry in self.files.items()
                if self._matches_glob(rel, filepath_globpattern)
                for chunk in entry["chunks"]
            ]

        scored: list[tuple[float, dict[str, Any]]] = []
        for chunk in candidates:
            c_toks = _tokens(chunk["text"] + " " + chunk["metadata"]["path"])
            matched = q_toks & c_toks
            if not matched:
                continue
            weight = sum(2.0 if any(ch.isdigit() for ch in t) else 1.0 for t in matched)
            denom = sum(2.0 if any(ch.isdigit() for ch in t) else 1.0 for t in q_toks)
            sim = min(0.99, round(weight / max(1.0, denom) * 0.85 + 0.14, 4))
            dist = round(1.0 - sim, 4)
            scored.append(
                (
                    dist,
                    {
                        "text": chunk["text"],
                        "metadata": dict(chunk["metadata"]),
                        "dist": dist,
                    },
                )
            )
        scored.sort(key=lambda pair: pair[0])
        return [item for _, item in scored[: max(1, k)]]


class LiveMockPathwayServer:
    """Ephemeral loopback-only (127.0.0.1) live-sync Pathway v0.35.0 HTTP simulator."""

    def __init__(
        self,
        watch_dir: Path,
        *,
        host: str = "127.0.0.1",
        poll_interval: float = 0.2,
    ) -> None:
        if host != "127.0.0.1":
            raise ValueError("LiveMockPathwayServer must bind strictly to 127.0.0.1.")
        self.host = host
        self.port: int = 0
        self.poll_interval = poll_interval
        self.state = _LiveIndexState(watch_dir)
        self._stop_event = threading.Event()
        self._httpd: ThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._watcher_thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def sync_now(self) -> dict[str, int]:
        return self.state.sync_now()

    def _watch_loop(self) -> None:
        while not self._stop_event.wait(self.poll_interval):
            try:
                self.state.sync_now()
            except (OSError, UnsafePathError):
                continue

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _read_body(self) -> bytes | None:
                raw_len = self.headers.get("Content-Length") or "0"
                try:
                    length = int(raw_len)
                except ValueError:
                    self._send_json(400, {"detail": "Invalid Content-Length header"})
                    return None
                if length < 0:
                    self._send_json(400, {"detail": "Negative Content-Length header"})
                    return None
                if length > _MAX_REQUEST_BYTES:
                    self._send_json(413, {"detail": "Payload too large"})
                    return None
                return self.rfile.read(length) if length > 0 else b""

            def _read_json(self, body: bytes) -> dict[str, Any] | None:
                if not body:
                    return {}
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except ValueError:
                    self._send_json(400, {"detail": "Invalid JSON body"})
                    return None
                if not isinstance(parsed, dict):
                    self._send_json(400, {"detail": "Expected JSON object body"})
                    return None
                return parsed

            def _send_json(self, code: int, payload: Any) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                path = urlparse(self.path).path
                # Like the real server, every endpoint accepts POST only
                if path in _ENDPOINTS:
                    self._send_json(405, {"detail": f"Method not allowed: use POST {path}"})
                    return
                self._send_json(404, {"detail": f"Unknown endpoint: {path}"})

            def do_POST(self) -> None:
                path = urlparse(self.path).path
                body = self._read_body()
                if body is None:
                    return
                data = self._read_json(body)
                if data is None:
                    return

                if path == "/v1/statistics":
                    self._send_json(200, state.statistics())
                    return
                if path == "/v2/list_documents":
                    glob_pat = data.get("filepath_globpattern")
                    if glob_pat is not None and not isinstance(glob_pat, str):
                        self._send_json(400, {"detail": "filepath_globpattern must be a string"})
                        return
                    self._send_json(
                        200,
                        state.list_documents(glob_pat, return_status=bool(data.get("return_status", False))),
                    )
                    return
                if path == "/v1/retrieve":
                    query = str(data.get("query") or "").strip()
                    if not query:
                        self._send_json(400, {"detail": "query must not be empty"})
                        return
                    raw_k = data.get("k", 3)
                    if isinstance(raw_k, bool) or not isinstance(raw_k, int) or raw_k <= 0:
                        self._send_json(400, {"detail": "k must be a positive integer"})
                        return
                    glob_pat = data.get("filepath_globpattern")
                    if glob_pat is not None and not isinstance(glob_pat, str):
                        self._send_json(400, {"detail": "filepath_globpattern must be a string"})
                        return
                    hits = state.retrieve(query, k=raw_k, filepath_globpattern=glob_pat)
                    self._send_json(200, hits)
                    return
                if path == "/v2/answer":
                    prompt = str(data.get("prompt") or "").strip()
                    if not prompt:
                        self._send_json(400, {"detail": "prompt must not be empty"})
                        return
                    hits = state.retrieve(prompt, k=3)
                    if hits:
                        answer = f"Live Pathway answer: {hits[0]['text']}"
                    else:
                        answer = "No relevant live documents found in the Pathway index."
                    payload: dict[str, Any] = {"response": answer}
                    if data.get("return_context_docs", False):
                        payload["context_docs"] = [
                            {"text": h["text"], "metadata": h["metadata"]} for h in hits
                        ]
                    self._send_json(200, payload)
                    return
                self._send_json(404, {"detail": f"Unknown endpoint: {path}"})

        return Handler

    def start(self) -> None:
        self.state.sync_now()
        self._stop_event.clear()
        self._httpd = ThreadingHTTPServer((self.host, 0), self._make_handler())
        self.port = int(self._httpd.server_address[1])
        self._server_thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._server_thread.start()
        self._watcher_thread = threading.Thread(target=self._watch_loop, daemon=True)
        self._watcher_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._server_thread is not None:
            self._server_thread.join(timeout=5)
            self._server_thread = None
        if self._watcher_thread is not None:
            self._watcher_thread.join(timeout=5)
            self._watcher_thread = None

    def __enter__(self) -> LiveMockPathwayServer:
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()
