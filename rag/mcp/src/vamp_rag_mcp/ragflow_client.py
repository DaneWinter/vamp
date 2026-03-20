"""RAGFlow REST API client.

Wraps the RAGFlow HTTP API (base: /api/v1) with a clean async Python interface.

Authentication: ``Authorization: Bearer <api_key>``

Response envelope:
  - Success: ``{"code": 0, "data": ...}``
  - Error:   ``{"code": <nonzero>, "message": "..."}``

All methods raise :class:`RAGFlowError` for API-level errors (non-zero ``code``).
Network errors (e.g. ``httpx.ConnectError``) propagate unchanged so callers
can distinguish *server error* from *server unreachable*.
"""

from __future__ import annotations

import io
from typing import Any

import httpx


class RAGFlowError(Exception):
    """Raised when the RAGFlow API returns a non-zero error code."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"RAGFlow API error {code}: {message}")


def _check(response_json: dict[str, Any]) -> Any:
    """Check the response envelope and return ``data``, or raise :class:`RAGFlowError`."""
    code = response_json.get("code", 0)
    if code != 0:
        message = response_json.get("message", "Unknown error")
        raise RAGFlowError(code=code, message=message)
    return response_json.get("data")


class RAGFlowClient:
    """Async client for the RAGFlow REST API.

    Parameters
    ----------
    base_url:
        RAGFlow server URL, e.g. ``http://localhost:9380``.
    api_key:
        API key issued by RAGFlow (Settings → API Key).
    timeout:
        HTTP request timeout in seconds (default 30).
    """

    def __init__(
        self,
        base_url: str = "http://localhost:9380",
        api_key: str = "",
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        self._timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self._base_url}/api/v1/{path.lstrip('/')}"

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            headers=self._headers,
            timeout=self._timeout,
        )

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def health_check(self) -> bool:
        """Return True if RAGFlow is reachable, False otherwise.

        Uses ``GET /api/v1/datasets`` as a lightweight probe.  Any HTTP
        response (even an auth error) means the server is up.
        """
        try:
            async with self._client() as c:
                await c.get(self._url("datasets"))
            return True
        except httpx.ConnectError:
            return False
        except httpx.TransportError:
            return False

    async def is_healthy(self) -> bool:
        """Return True if RAGFlow is reachable, False otherwise.

        Boolean alias for :meth:`health_check`.  Never raises — returns
        ``False`` for any connectivity problem.
        """
        return await self.health_check()

    # ------------------------------------------------------------------
    # Dataset CRUD
    # ------------------------------------------------------------------

    async def create_dataset(
        self,
        name: str,
        chunk_method: str = "naive",
        description: str = "",
        embedding_model: str = "",
        permission: str = "me",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Create a new dataset (knowledge base).

        POST /api/v1/datasets

        Returns the created dataset dict.
        """
        payload: dict[str, Any] = {"name": name, "chunk_method": chunk_method, "permission": permission}
        if description:
            payload["description"] = description
        if embedding_model:
            payload["embedding_model"] = embedding_model
        payload.update(kwargs)

        async with self._client() as c:
            resp = await c.post(self._url("datasets"), json=payload)
            resp.raise_for_status()
        return _check(resp.json())

    async def list_datasets(
        self,
        name: str | None = None,
        page: int = 1,
        page_size: int = 30,
    ) -> list[dict[str, Any]]:
        """List datasets, optionally filtered by name.

        GET /api/v1/datasets

        Returns a list of dataset dicts.
        """
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if name is not None:
            params["name"] = name

        async with self._client() as c:
            resp = await c.get(self._url("datasets"), params=params)
            resp.raise_for_status()
        return _check(resp.json()) or []

    async def get_dataset(self, dataset_id: str) -> dict[str, Any]:
        """Retrieve a single dataset by ID.

        GET /api/v1/datasets?id={dataset_id}

        Returns the dataset dict, or raises :class:`RAGFlowError` if not found.
        """
        async with self._client() as c:
            resp = await c.get(self._url("datasets"), params={"id": dataset_id})
            resp.raise_for_status()
        datasets = _check(resp.json()) or []
        if not datasets:
            raise RAGFlowError(code=1001, message=f"Dataset not found: {dataset_id}")
        return datasets[0]

    async def delete_datasets(self, ids: list[str]) -> None:
        """Delete datasets by ID list.

        DELETE /api/v1/datasets  (body: {"ids": [...]})
        """
        payload = {"ids": ids}
        async with self._client() as c:
            resp = await c.request("DELETE", self._url("datasets"), json=payload)
            resp.raise_for_status()
        _check(resp.json())

    async def delete_dataset(self, dataset_id: str) -> None:
        """Delete a single dataset by ID.

        Convenience alias for :meth:`delete_datasets` with a single ID.
        """
        await self.delete_datasets(ids=[dataset_id])

    # ------------------------------------------------------------------
    # Document operations
    # ------------------------------------------------------------------

    async def upload_document(
        self,
        dataset_id: str,
        filename: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> list[dict[str, Any]]:
        """Upload a document file to a dataset.

        POST /api/v1/datasets/{dataset_id}/documents  (multipart/form-data)

        Returns a list of created document dicts.
        """
        # Build multipart without the Content-Type JSON header
        headers = {k: v for k, v in self._headers.items() if k != "Content-Type"}
        files = {"file": (filename, io.BytesIO(content), content_type)}

        async with httpx.AsyncClient(headers=headers, timeout=self._timeout) as c:
            resp = await c.post(
                self._url(f"datasets/{dataset_id}/documents"),
                files=files,
            )
            resp.raise_for_status()
        return _check(resp.json()) or []

    async def ingest_text(
        self,
        dataset_id: str,
        text: str,
        source_label: str,
    ) -> list[dict[str, Any]]:
        """Ingest raw text as a ``.txt`` document.

        Encodes ``text`` as UTF-8 bytes and uploads it with the filename
        ``<source_label>.txt``.

        Returns a list of created document dicts.
        """
        return await self.upload_document(
            dataset_id=dataset_id,
            filename=f"{source_label}.txt",
            content=text.encode("utf-8"),
            content_type="text/plain",
        )

    async def list_documents(
        self,
        dataset_id: str,
        page: int = 1,
        page_size: int = 30,
        keywords: str | None = None,
    ) -> list[dict[str, Any]]:
        """List documents in a dataset.

        GET /api/v1/datasets/{dataset_id}/documents

        Returns a list of document dicts (``data.docs``).
        """
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if keywords is not None:
            params["keywords"] = keywords

        async with self._client() as c:
            resp = await c.get(
                self._url(f"datasets/{dataset_id}/documents"),
                params=params,
            )
            resp.raise_for_status()
        data = _check(resp.json()) or {}
        # API wraps docs in data.docs
        if isinstance(data, dict):
            return data.get("docs", [])
        return data

    async def delete_documents(self, dataset_id: str, ids: list[str]) -> None:
        """Delete documents by ID list.

        DELETE /api/v1/datasets/{dataset_id}/documents  (body: {"ids": [...]})
        """
        payload = {"ids": ids}
        async with self._client() as c:
            resp = await c.request(
                "DELETE",
                self._url(f"datasets/{dataset_id}/documents"),
                json=payload,
            )
            resp.raise_for_status()
        _check(resp.json())

    async def delete_document(self, dataset_id: str, doc_id: str) -> None:
        """Delete a single document by ID.

        Convenience alias for :meth:`delete_documents` with a single document ID.
        """
        await self.delete_documents(dataset_id=dataset_id, ids=[doc_id])

    async def update_document_metadata(
        self,
        dataset_id: str,
        document_id: str,
        metadata: dict[str, Any],
    ) -> None:
        """Update document configuration / metadata fields.

        PUT /api/v1/datasets/{dataset_id}/documents/{document_id}

        ``metadata`` is a free-form dict of fields to update (e.g.
        ``{"title": "...", "authors": "...", "year": 2023, "doi": "..."}``)
        passed directly as the request body.
        """
        async with self._client() as c:
            resp = await c.put(
                self._url(f"datasets/{dataset_id}/documents/{document_id}"),
                json=metadata,
            )
            resp.raise_for_status()
        _check(resp.json())

    # ------------------------------------------------------------------
    # Retrieval / Query
    # ------------------------------------------------------------------

    async def query(
        self,
        question: str,
        dataset_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        similarity_threshold: float = 0.2,
        vector_similarity_weight: float = 0.3,
        top_k: int = 1024,
        page: int = 1,
        page_size: int = 30,
        keyword: bool = False,
        highlight: bool = False,
        rerank_id: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve chunks from datasets using semantic search.

        POST /api/v1/retrieval

        Returns a dict with keys ``chunks``, ``doc_aggs``, ``total``.
        """
        payload: dict[str, Any] = {
            "question": question,
            "similarity_threshold": similarity_threshold,
            "vector_similarity_weight": vector_similarity_weight,
            "top_k": top_k,
            "page": page,
            "page_size": page_size,
            "keyword": keyword,
            "highlight": highlight,
        }
        if dataset_ids is not None:
            payload["dataset_ids"] = dataset_ids
        if document_ids is not None:
            payload["document_ids"] = document_ids
        if rerank_id is not None:
            payload["rerank_id"] = rerank_id

        async with self._client() as c:
            resp = await c.post(self._url("retrieval"), json=payload)
            resp.raise_for_status()
        return _check(resp.json()) or {}

    async def query_document(
        self,
        question: str,
        dataset_id: str,
        document_id: str,
        similarity_threshold: float = 0.2,
        top_k: int = 1024,
    ) -> dict[str, Any]:
        """Retrieve chunks scoped to a single document.

        Convenience wrapper around :meth:`query` that passes both
        ``dataset_ids`` and ``document_ids`` to restrict retrieval to one
        document only.
        """
        return await self.query(
            question=question,
            dataset_ids=[dataset_id],
            document_ids=[document_id],
            similarity_threshold=similarity_threshold,
            top_k=top_k,
        )

    # ------------------------------------------------------------------
    # Chunk operations
    # ------------------------------------------------------------------

    async def list_chunks(
        self,
        dataset_id: str,
        document_id: str,
        page: int = 1,
        page_size: int = 30,
        keywords: str | None = None,
    ) -> dict[str, Any]:
        """List chunks for a document.

        GET /api/v1/datasets/{dataset_id}/documents/{document_id}/chunks

        Returns the full data dict with keys ``chunks``, ``doc``, ``total``.
        """
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if keywords is not None:
            params["keywords"] = keywords

        async with self._client() as c:
            resp = await c.get(
                self._url(f"datasets/{dataset_id}/documents/{document_id}/chunks"),
                params=params,
            )
            resp.raise_for_status()
        return _check(resp.json()) or {}

    async def get_chunk(
        self,
        dataset_id: str,
        document_id: str,
        chunk_id: str,
    ) -> dict[str, Any]:
        """Retrieve a specific chunk by ID.

        There is no dedicated single-chunk endpoint in RAGFlow; this method
        uses the list endpoint with an ``id`` filter and returns the first
        (and only) matching chunk.

        GET /api/v1/datasets/{dataset_id}/documents/{document_id}/chunks?id={chunk_id}

        Raises :class:`RAGFlowError` if the chunk is not found.
        """
        params = {"id": chunk_id}

        async with self._client() as c:
            resp = await c.get(
                self._url(f"datasets/{dataset_id}/documents/{document_id}/chunks"),
                params=params,
            )
            resp.raise_for_status()
        data = _check(resp.json()) or {}
        chunks = data.get("chunks", [])
        if not chunks:
            raise RAGFlowError(code=1001, message=f"Chunk not found: {chunk_id}")
        return chunks[0]
