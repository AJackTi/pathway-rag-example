"""Typed Pathway v0.35.0 VectorStoreServer & BaseRAGQuestionAnswerer REST client."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from pathway_rag.config import Settings

_BEARER_RE = re.compile(r"Bearer\s+\S+", re.IGNORECASE)


class PathwayAPIError(RuntimeError):
    """Raised when Pathway REST API returns an HTTP error, invalid JSON, or fails to connect."""

    def __init__(self, status_code: int, endpoint: str, detail: str) -> None:
        self.status_code = status_code
        self.endpoint = endpoint
        self.detail = detail
        super().__init__(f"Pathway API error ({status_code}) on {endpoint}: {detail}")


@dataclass(frozen=True)
class IndexStatistics:
    file_count: int
    last_modified: int | float | None = None
    last_indexed: int | float | None = None


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    dist: float
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerResult:
    response: str
    context_docs: list[dict[str, Any]] = field(default_factory=list)


class PathwayClient:
    """Synchronous typed client matching Pathway v0.35.0 `/v1/*` and `/v2/*` endpoints."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self._owns_client = http_client is None
        self._client = (
            http_client
            if http_client is not None
            else httpx.Client(
                base_url=settings.base_url,
                timeout=httpx.Timeout(settings.timeout_seconds),
            )
        )

    def __enter__(self) -> PathwayClient:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        return headers

    def _redact(self, text: str) -> str:
        sanitized = _BEARER_RE.sub("Bearer [REDACTED]", text)
        if self.settings.api_key:
            sanitized = sanitized.replace(self.settings.api_key, "[REDACTED]")
        return sanitized

    def _request_json(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        headers = self._headers()
        extra = kwargs.pop("headers", None)
        if extra:
            headers.update(extra)
        try:
            response = self._client.request(method, endpoint, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise PathwayAPIError(0, endpoint, self._redact(str(exc))) from None
        if not response.is_success:
            detail = response.text.strip()
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    detail = str(payload.get("detail") or payload.get("message") or detail)
            except ValueError:
                pass
            raise PathwayAPIError(
                response.status_code,
                endpoint,
                self._redact(detail or response.reason_phrase or "HTTP error"),
            )
        try:
            return response.json()
        except ValueError:
            raise PathwayAPIError(
                response.status_code,
                endpoint,
                "Expected JSON response body from Pathway server.",
            ) from None

    def statistics(
        self,
        *,
        metadata_filter: str | None = None,
        filepath_globpattern: str | None = None,
    ) -> IndexStatistics:
        """POST /v1/statistics — live document count and last_modified/last_indexed timestamps."""
        body: dict[str, Any] = {}
        if metadata_filter:
            body["metadata_filter"] = metadata_filter
        if filepath_globpattern:
            body["filepath_globpattern"] = filepath_globpattern
        data = self._request_json("POST", "/v1/statistics", json=body)
        d = data if isinstance(data, dict) else {}
        return IndexStatistics(
            file_count=int(d.get("file_count") or 0),
            last_modified=d.get("last_modified"),
            last_indexed=d.get("last_indexed"),
        )

    def inputs(
        self,
        *,
        metadata_filter: str | None = None,
        filepath_globpattern: str | None = None,
    ) -> list[dict[str, Any]]:
        """POST /v1/inputs — list all live-indexed file metadata entries."""
        body: dict[str, Any] = {}
        if metadata_filter:
            body["metadata_filter"] = metadata_filter
        if filepath_globpattern:
            body["filepath_globpattern"] = filepath_globpattern
        data = self._request_json("POST", "/v1/inputs", json=body)
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []

    def retrieve(
        self,
        query: str,
        *,
        k: int = 3,
        metadata_filter: str | None = None,
        filepath_globpattern: str | None = None,
    ) -> list[RetrievedChunk]:
        """POST /v1/retrieve — top-K similarity search against Pathway's real-time index."""
        if not query or not query.strip():
            raise ValueError("Query must not be empty.")
        if k <= 0:
            raise ValueError("k must be > 0.")
        body: dict[str, Any] = {"query": query.strip(), "k": k}
        if metadata_filter:
            body["metadata_filter"] = metadata_filter
        if filepath_globpattern:
            body["filepath_globpattern"] = filepath_globpattern
        data = self._request_json("POST", "/v1/retrieve", json=body)
        if not isinstance(data, list):
            return []
        return [
            RetrievedChunk(
                text=str(item.get("text") or ""),
                dist=float(item.get("dist") or 0.0),
                metadata=dict(item.get("metadata") or {}),
            )
            for item in data
            if isinstance(item, dict)
        ]

    def answer(
        self,
        prompt: str,
        *,
        filters: str | None = None,
        model: str | None = None,
        return_context_docs: bool = True,
    ) -> AnswerResult:
        """POST /v2/answer — grounded live RAG answer with optional context documents."""
        if not prompt or not prompt.strip():
            raise ValueError("Prompt must not be empty.")
        body: dict[str, Any] = {
            "prompt": prompt.strip(),
            "return_context_docs": bool(return_context_docs),
        }
        if filters:
            body["filters"] = filters
        if model:
            body["model"] = model
        data = self._request_json("POST", "/v2/answer", json=body)
        if isinstance(data, str):
            return AnswerResult(response=data, context_docs=[])
        d = data if isinstance(data, dict) else {}
        return AnswerResult(
            response=str(d.get("response") or ""),
            context_docs=[c for c in (d.get("context_docs") or []) if isinstance(c, dict)],
        )

    def list_documents(self, *, metadata_filter: str | None = None) -> list[dict[str, Any]]:
        """POST /v2/list_documents — list indexed documents with status."""
        body: dict[str, Any] = {"return_status": True}
        if metadata_filter:
            body["metadata_filter"] = metadata_filter
        data = self._request_json("POST", "/v2/list_documents", json=body)
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
