"""Tests for RAGFlowClient.

RAGFlow API base: http://localhost:9380/api/v1
Auth: Authorization: Bearer <api_key>
Response envelope: {"code": 0, "data": ...} on success
                   {"code": <nonzero>, "message": "..."} on error
"""

import io
import pytest
import httpx
import respx

from vamp_rag_mcp import RAGFlowClient, RAGFlowError


BASE_URL = "http://localhost:9380"
API_KEY = "test-api-key-abc123"


@pytest.fixture
def client():
    return RAGFlowClient(base_url=BASE_URL, api_key=API_KEY)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_health_check_healthy(client):
    """Health check returns True when RAGFlow is reachable."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 0, "data": []})
    )
    result = await client.health_check()
    assert result is True


@respx.mock
@pytest.mark.asyncio
async def test_health_check_unreachable(client):
    """Health check returns False when RAGFlow is not reachable."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        side_effect=httpx.ConnectError("Connection refused")
    )
    result = await client.health_check()
    assert result is False


@respx.mock
@pytest.mark.asyncio
async def test_health_check_api_error_still_reachable(client):
    """Health check returns True even if the API returns an error — server is up."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(401, json={"code": 401, "message": "Unauthorized"})
    )
    result = await client.health_check()
    assert result is True


@respx.mock
@pytest.mark.asyncio
async def test_is_healthy_returns_true_when_reachable(client):
    """is_healthy returns True when RAGFlow is reachable."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 0, "data": []})
    )
    result = await client.is_healthy()
    assert result is True


@respx.mock
@pytest.mark.asyncio
async def test_is_healthy_returns_false_when_unreachable(client):
    """is_healthy returns False when RAGFlow is not reachable."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        side_effect=httpx.ConnectError("Connection refused")
    )
    result = await client.is_healthy()
    assert result is False


# ---------------------------------------------------------------------------
# Dataset CRUD
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_create_dataset(client):
    """Creates a dataset and returns its data dict."""
    respx.post(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "id": "ds-abc123",
                    "name": "papers",
                    "chunk_method": "paper",
                    "chunk_count": 0,
                    "document_count": 0,
                    "permission": "me",
                    "status": "1",
                    "create_time": 1745836841611,
                },
            },
        )
    )
    ds = await client.create_dataset(name="papers", chunk_method="paper")
    assert ds["id"] == "ds-abc123"
    assert ds["name"] == "papers"


@respx.mock
@pytest.mark.asyncio
async def test_create_dataset_api_error(client):
    """Raises RAGFlowError when API returns a non-zero code."""
    respx.post(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json={"code": 102, "message": "Duplicated dataset name."},
        )
    )
    with pytest.raises(RAGFlowError, match="Duplicated dataset name"):
        await client.create_dataset(name="papers")


@respx.mock
@pytest.mark.asyncio
async def test_list_datasets(client):
    """Lists datasets and returns a list of dicts."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": [
                    {"id": "ds-abc123", "name": "papers", "chunk_count": 10, "document_count": 2},
                    {"id": "ds-def456", "name": "notes", "chunk_count": 5, "document_count": 1},
                ],
            },
        )
    )
    datasets = await client.list_datasets()
    assert len(datasets) == 2
    assert datasets[0]["id"] == "ds-abc123"
    assert datasets[1]["name"] == "notes"


@respx.mock
@pytest.mark.asyncio
async def test_list_datasets_filtered_by_name(client):
    """Passes name filter as query param."""
    route = respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json={"code": 0, "data": [{"id": "ds-abc123", "name": "papers"}]},
        )
    )
    datasets = await client.list_datasets(name="papers")
    assert len(datasets) == 1
    assert "name=papers" in str(route.calls[0].request.url)


@respx.mock
@pytest.mark.asyncio
async def test_get_dataset(client):
    """Retrieves a single dataset by ID using the list endpoint with an id filter."""
    route = respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": [{"id": "ds-abc123", "name": "papers", "chunk_count": 10}],
            },
        )
    )
    ds = await client.get_dataset("ds-abc123")
    assert ds["id"] == "ds-abc123"
    assert ds["name"] == "papers"
    assert "id=ds-abc123" in str(route.calls[0].request.url)


@respx.mock
@pytest.mark.asyncio
async def test_get_dataset_not_found(client):
    """Raises RAGFlowError when the dataset is not found (empty list returned)."""
    respx.get(f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 0, "data": []})
    )
    with pytest.raises(RAGFlowError, match="Dataset not found"):
        await client.get_dataset("ds-nonexistent")


@respx.mock
@pytest.mark.asyncio
async def test_delete_datasets(client):
    """Deletes datasets by ID list."""
    respx.request("DELETE", f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 0})
    )
    await client.delete_datasets(ids=["ds-abc123", "ds-def456"])


@respx.mock
@pytest.mark.asyncio
async def test_delete_datasets_api_error(client):
    """Raises RAGFlowError on delete failure."""
    respx.request("DELETE", f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 102, "message": "Dataset not found."})
    )
    with pytest.raises(RAGFlowError, match="Dataset not found"):
        await client.delete_datasets(ids=["ds-nonexistent"])


@respx.mock
@pytest.mark.asyncio
async def test_delete_dataset_single(client):
    """delete_dataset wraps delete_datasets with a single ID."""
    route = respx.request("DELETE", f"{BASE_URL}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json={"code": 0})
    )
    await client.delete_dataset("ds-abc123")
    import json
    body = json.loads(route.calls[0].request.content)
    assert body["ids"] == ["ds-abc123"]


# ---------------------------------------------------------------------------
# Document upload / list / delete
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_upload_document(client):
    """Uploads a file and returns document metadata."""
    dataset_id = "ds-abc123"
    respx.post(f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": [
                    {
                        "id": "doc-xyz789",
                        "name": "paper.pdf",
                        "size": 17966,
                        "type": "pdf",
                        "run": "UNSTART",
                        "chunk_method": "paper",
                    }
                ],
            },
        )
    )
    file_content = b"%PDF-1.4 fake pdf content"
    docs = await client.upload_document(
        dataset_id=dataset_id,
        filename="paper.pdf",
        content=file_content,
    )
    assert len(docs) == 1
    assert docs[0]["id"] == "doc-xyz789"
    assert docs[0]["name"] == "paper.pdf"


@respx.mock
@pytest.mark.asyncio
async def test_upload_document_api_error(client):
    """Raises RAGFlowError when upload fails."""
    dataset_id = "ds-abc123"
    respx.post(f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents").mock(
        return_value=httpx.Response(
            200,
            json={"code": 102, "message": "File type not supported."},
        )
    )
    with pytest.raises(RAGFlowError, match="File type not supported"):
        await client.upload_document(
            dataset_id=dataset_id,
            filename="bad.xyz",
            content=b"data",
        )


@respx.mock
@pytest.mark.asyncio
async def test_ingest_text(client):
    """Ingests raw text by creating a .txt document and returns doc metadata."""
    dataset_id = "ds-abc123"
    respx.post(f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": [
                    {
                        "id": "doc-text001",
                        "name": "Smith2023.txt",
                        "size": 42,
                        "type": "txt",
                        "run": "UNSTART",
                        "chunk_method": "naive",
                    }
                ],
            },
        )
    )
    docs = await client.ingest_text(
        dataset_id=dataset_id,
        text="Abstract: This paper explores...",
        source_label="Smith2023",
    )
    assert docs[0]["name"] == "Smith2023.txt"


@respx.mock
@pytest.mark.asyncio
async def test_list_documents(client):
    """Lists documents in a dataset."""
    dataset_id = "ds-abc123"
    respx.get(f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "docs": [
                        {"id": "doc-xyz789", "name": "paper.pdf", "run": "DONE", "chunk_count": 12},
                    ],
                    "total_datasets": 1,
                },
            },
        )
    )
    docs = await client.list_documents(dataset_id=dataset_id)
    assert len(docs) == 1
    assert docs[0]["id"] == "doc-xyz789"


@respx.mock
@pytest.mark.asyncio
async def test_delete_documents(client):
    """Deletes documents by ID list."""
    dataset_id = "ds-abc123"
    respx.request("DELETE", f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents").mock(
        return_value=httpx.Response(200, json={"code": 0})
    )
    await client.delete_documents(dataset_id=dataset_id, ids=["doc-xyz789"])


@respx.mock
@pytest.mark.asyncio
async def test_delete_document_single(client):
    """delete_document wraps delete_documents with a single document ID."""
    dataset_id = "ds-abc123"
    route = respx.request(
        "DELETE", f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents"
    ).mock(return_value=httpx.Response(200, json={"code": 0}))
    await client.delete_document(dataset_id=dataset_id, doc_id="doc-xyz789")
    import json
    body = json.loads(route.calls[0].request.content)
    assert body["ids"] == ["doc-xyz789"]


@respx.mock
@pytest.mark.asyncio
async def test_update_document_metadata(client):
    """Updates document title/authors/year/DOI via PUT."""
    dataset_id = "ds-abc123"
    doc_id = "doc-xyz789"
    respx.put(f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents/{doc_id}").mock(
        return_value=httpx.Response(200, json={"code": 0})
    )
    await client.update_document_metadata(
        dataset_id=dataset_id,
        document_id=doc_id,
        metadata={"title": "My Paper", "authors": "Smith, J.", "year": 2023, "doi": "10.1234/abc"},
    )


# ---------------------------------------------------------------------------
# Retrieval / Query
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_query(client):
    """Queries datasets and returns chunk list."""
    respx.post(f"{BASE_URL}/api/v1/retrieval").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "chunks": [
                        {
                            "id": "chunk-001",
                            "content": "This paper explores attention mechanisms.",
                            "document_id": "doc-xyz789",
                            "document_keyword": "paper.pdf",
                            "similarity": 0.967,
                            "vector_similarity": 0.889,
                            "term_similarity": 1.0,
                        }
                    ],
                    "doc_aggs": [{"doc_id": "doc-xyz789", "doc_name": "paper.pdf", "count": 1}],
                    "total": 1,
                },
            },
        )
    )
    result = await client.query(
        question="What is attention?",
        dataset_ids=["ds-abc123"],
        similarity_threshold=0.2,
        top_k=10,
    )
    assert result["total"] == 1
    assert len(result["chunks"]) == 1
    assert result["chunks"][0]["id"] == "chunk-001"
    assert result["chunks"][0]["similarity"] == 0.967


@respx.mock
@pytest.mark.asyncio
async def test_query_document(client):
    """Queries within a specific document only."""
    respx.post(f"{BASE_URL}/api/v1/retrieval").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "chunks": [
                        {
                            "id": "chunk-002",
                            "content": "Transformer architecture overview.",
                            "document_id": "doc-xyz789",
                            "document_keyword": "paper.pdf",
                            "similarity": 0.85,
                            "vector_similarity": 0.80,
                            "term_similarity": 0.90,
                        }
                    ],
                    "doc_aggs": [],
                    "total": 1,
                },
            },
        )
    )
    result = await client.query_document(
        question="transformer",
        dataset_id="ds-abc123",
        document_id="doc-xyz789",
    )
    assert result["chunks"][0]["document_id"] == "doc-xyz789"


@respx.mock
@pytest.mark.asyncio
async def test_query_api_error(client):
    """Raises RAGFlowError when retrieval fails."""
    respx.post(f"{BASE_URL}/api/v1/retrieval").mock(
        return_value=httpx.Response(
            200,
            json={"code": 102, "message": "No valid datasets provided."},
        )
    )
    with pytest.raises(RAGFlowError, match="No valid datasets"):
        await client.query(question="test", dataset_ids=["bad-id"])


# ---------------------------------------------------------------------------
# Chunk retrieval
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_list_chunks(client):
    """Lists chunks for a document."""
    dataset_id = "ds-abc123"
    doc_id = "doc-xyz789"
    respx.get(
        f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents/{doc_id}/chunks"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "chunks": [
                        {
                            "id": "chunk-001",
                            "content": "First chunk content.",
                            "document_id": doc_id,
                            "available": True,
                            "important_keywords": "attention",
                            "positions": [],
                        }
                    ],
                    "doc": {"id": doc_id, "name": "paper.pdf"},
                    "total": 1,
                },
            },
        )
    )
    result = await client.list_chunks(dataset_id=dataset_id, document_id=doc_id)
    assert result["total"] == 1
    assert result["chunks"][0]["id"] == "chunk-001"


@respx.mock
@pytest.mark.asyncio
async def test_get_chunk(client):
    """Retrieves a specific chunk by ID using the list endpoint with id filter."""
    dataset_id = "ds-abc123"
    doc_id = "doc-xyz789"
    chunk_id = "chunk-001"
    route = respx.get(
        f"{BASE_URL}/api/v1/datasets/{dataset_id}/documents/{doc_id}/chunks"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "chunks": [
                        {
                            "id": chunk_id,
                            "content": "Specific chunk content.",
                            "document_id": doc_id,
                            "available": True,
                            "important_keywords": "",
                            "positions": [],
                        }
                    ],
                    "doc": {"id": doc_id, "name": "paper.pdf"},
                    "total": 1,
                },
            },
        )
    )
    chunk = await client.get_chunk(
        dataset_id=dataset_id,
        document_id=doc_id,
        chunk_id=chunk_id,
    )
    assert chunk["id"] == chunk_id
    assert "id=" in str(route.calls[0].request.url)


# ---------------------------------------------------------------------------
# Connection errors propagate correctly
# ---------------------------------------------------------------------------


@respx.mock
@pytest.mark.asyncio
async def test_create_dataset_connection_error(client):
    """Re-raises httpx.ConnectError when RAGFlow is unreachable."""
    respx.post(f"{BASE_URL}/api/v1/datasets").mock(
        side_effect=httpx.ConnectError("Connection refused")
    )
    with pytest.raises(httpx.ConnectError):
        await client.create_dataset(name="papers")


@respx.mock
@pytest.mark.asyncio
async def test_query_connection_error(client):
    """Re-raises httpx.ConnectError when RAGFlow is unreachable during query."""
    respx.post(f"{BASE_URL}/api/v1/retrieval").mock(
        side_effect=httpx.ConnectError("Connection refused")
    )
    with pytest.raises(httpx.ConnectError):
        await client.query(question="test", dataset_ids=["ds-abc123"])
