"""Tests for VampRagServer.

Uses unittest.mock to mock RAGFlowClient. All handler methods are async,
so tests use pytest-asyncio.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from vamp_rag_mcp.server import VampRagServer
from vamp_rag_mcp.ragflow_client import RAGFlowError


@pytest.fixture
def mock_ragflow():
    """Create a mock RAGFlowClient with async methods."""
    client = AsyncMock()
    client.health_check = AsyncMock(return_value=True)
    client.is_healthy = AsyncMock(return_value=True)
    client.create_dataset = AsyncMock(return_value={"id": "ds-123", "name": "test"})
    client.list_datasets = AsyncMock(return_value=[])
    client.delete_dataset = AsyncMock()
    client.upload_document = AsyncMock(return_value=[{"id": "doc-1", "name": "test.pdf"}])
    client.ingest_text = AsyncMock(return_value=[{"id": "doc-2", "name": "notes.txt"}])
    client.list_documents = AsyncMock(return_value=[])
    client.delete_document = AsyncMock()
    client.update_document_metadata = AsyncMock()
    client.query = AsyncMock(return_value={
        "chunks": [
            {
                "content": "Protein folding results...",
                "document_keyword": "smith2025.pdf",
                "dataset_id": "ds-123",
                "document_id": "doc-1",
                "chunk_id": "chunk-1",
                "similarity": 0.94,
                "positions": [[12]],
            }
        ],
        "total": 1,
    })
    client.query_document = AsyncMock(return_value={
        "chunks": [],
        "total": 0,
    })
    client.get_chunk = AsyncMock(return_value={
        "content": "Some chunk content",
        "chunk_id": "chunk-1",
    })
    return client


@pytest.fixture
def mock_registry():
    """Create a mock ProjectRegistry."""
    registry = MagicMock()
    registry.list_projects.return_value = []
    registry.get_project.return_value = None
    registry.add_project.return_value = {
        "name": "test-project",
        "dataset_id": "ds-123",
        "status": "active",
    }
    registry.update_status = MagicMock()
    registry.update_project = MagicMock()
    registry.remove_project = MagicMock()
    registry.acquire_lock = MagicMock()
    registry.release_lock = MagicMock()
    return registry


@pytest.fixture
def server(mock_ragflow, mock_registry):
    """Create a VampRagServer with mocked dependencies."""
    return VampRagServer(ragflow=mock_ragflow, registry=mock_registry)


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_status_no_active_project(server):
    """Status returns info when no project is active."""
    result = await server.handle_rag_status()
    assert result["active_project"] is None
    assert result["ragflow_healthy"] is True


@pytest.mark.asyncio
async def test_status_ragflow_down(server, mock_ragflow):
    """Status reports unhealthy when RAGFlow is down."""
    mock_ragflow.health_check.return_value = False
    result = await server.handle_rag_status()
    assert result["ragflow_healthy"] is False


# ---------------------------------------------------------------------------
# Init project
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_init_creates_project(server, mock_ragflow, mock_registry):
    """Init creates a dataset and registers the project."""
    result = await server.handle_rag_init_project("test-project")
    assert result["name"] == "test-project"
    assert result["dataset_id"] == "ds-123"
    mock_ragflow.create_dataset.assert_awaited_once()
    mock_registry.add_project.assert_called_once_with("test-project", "ds-123")
    assert server._active_project == "test-project"


@pytest.mark.asyncio
async def test_init_fails_without_ragflow(server, mock_ragflow):
    """Init returns error when RAGFlow is down."""
    mock_ragflow.health_check.return_value = False
    result = await server.handle_rag_init_project("test-project")
    assert result["error"] == "ragflow_unavailable"


# ---------------------------------------------------------------------------
# Suspend / Resume
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_suspend_clears_active_project(server, mock_registry):
    """Suspend clears the active project."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_registry.get_project.return_value = {
        "name": "test-project",
        "dataset_id": "ds-123",
        "status": "active",
    }
    result = await server.handle_rag_suspend_project()
    assert result["status"] == "suspended"
    assert server._active_project is None
    assert server._active_dataset_id is None
    mock_registry.update_status.assert_called_with("test-project", "suspended")


@pytest.mark.asyncio
async def test_resume_project(server, mock_ragflow, mock_registry):
    """Resume sets a suspended project as active."""
    mock_registry.get_project.return_value = {
        "name": "my-project",
        "dataset_id": "ds-456",
        "status": "suspended",
    }
    result = await server.handle_rag_resume_project("my-project")
    assert result["name"] == "my-project"
    assert server._active_project == "my-project"
    assert server._active_dataset_id == "ds-456"
    mock_registry.update_status.assert_called_with("my-project", "active")


# ---------------------------------------------------------------------------
# List projects
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_projects(server, mock_registry):
    """List projects returns all projects from registry."""
    mock_registry.list_projects.return_value = [
        {"name": "proj-a", "status": "active"},
        {"name": "proj-b", "status": "suspended"},
    ]
    result = await server.handle_rag_list_projects()
    assert len(result["projects"]) == 2


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ingest_requires_active_project(server):
    """Ingest returns error when no project is active."""
    result = await server.handle_rag_ingest("/some/file.pdf")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_ingest_uploads_document(server, mock_ragflow, tmp_path):
    """Ingest uploads a file to the active dataset."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"

    test_file = tmp_path / "test.pdf"
    test_file.write_bytes(b"fake pdf content")

    result = await server.handle_rag_ingest(str(test_file))
    assert "documents" in result
    mock_ragflow.upload_document.assert_awaited_once()


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_requires_active_project(server):
    """Query returns error when no project is active."""
    result = await server.handle_rag_query("What is protein folding?")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_query_returns_chunks(server, mock_ragflow):
    """Query returns formatted chunks with citations."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"

    result = await server.handle_rag_query("What is protein folding?", top_k=5)
    assert "chunks" in result
    assert result["query"] == "What is protein folding?"
    assert result["total_results"] == 1
    mock_ragflow.query.assert_awaited_once()


# ---------------------------------------------------------------------------
# Ingest text
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ingest_text_requires_active_project(server):
    """Ingest text returns error when no project is active."""
    result = await server.handle_rag_ingest_text("Some notes", "notes.txt")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_ingest_text_uploads_text(server, mock_ragflow):
    """Ingest text calls ingest_text on the client and returns documents."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"

    result = await server.handle_rag_ingest_text("Some notes about protein folding", "notes.txt")
    assert "documents" in result
    assert result["source"] == "notes.txt"
    mock_ragflow.ingest_text.assert_awaited_once_with(
        dataset_id="ds-123",
        text="Some notes about protein folding",
        source_label="notes.txt",
    )


# ---------------------------------------------------------------------------
# List documents
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_documents_requires_active_project(server):
    """List documents returns error when no project is active."""
    result = await server.handle_rag_list_documents()
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_list_documents_returns_document_list(server, mock_ragflow):
    """List documents returns documents from the active dataset."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.list_documents.return_value = [
        {"id": "doc-1", "name": "paper.pdf"},
        {"id": "doc-2", "name": "notes.txt"},
    ]

    result = await server.handle_rag_list_documents()
    assert "documents" in result
    assert result["total"] == 2
    mock_ragflow.list_documents.assert_awaited_once_with(dataset_id="ds-123")


# ---------------------------------------------------------------------------
# Query document
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_document_requires_active_project(server):
    """Query document returns error when no project is active."""
    result = await server.handle_rag_query_document("doc-1", "What is folding?")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_query_document_returns_scoped_results(server, mock_ragflow):
    """Query document returns chunks scoped to the given document."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.query_document.return_value = {
        "chunks": [{"content": "Relevant passage", "chunk_id": "chunk-5"}],
        "total": 1,
    }

    result = await server.handle_rag_query_document("doc-1", "What is folding?")
    assert "chunks" in result
    assert result["document_id"] == "doc-1"
    assert result["total_results"] == 1
    mock_ragflow.query_document.assert_awaited_once_with(
        question="What is folding?",
        dataset_id="ds-123",
        document_id="doc-1",
    )


# ---------------------------------------------------------------------------
# Get chunk
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_chunk_requires_active_project(server):
    """Get chunk returns error when no project is active."""
    result = await server.handle_rag_get_chunk("chunk-1")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_get_chunk_returns_chunk_data(server, mock_ragflow):
    """Get chunk searches documents and returns the matching chunk."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.list_documents.return_value = [{"id": "doc-1", "name": "paper.pdf"}]
    mock_ragflow.get_chunk.return_value = {
        "content": "Some chunk content",
        "chunk_id": "chunk-1",
    }

    result = await server.handle_rag_get_chunk("chunk-1")
    assert "chunk" in result
    assert result["chunk"]["chunk_id"] == "chunk-1"
    mock_ragflow.get_chunk.assert_awaited_once_with(
        dataset_id="ds-123",
        document_id="doc-1",
        chunk_id="chunk-1",
    )


# ---------------------------------------------------------------------------
# Delete document
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_delete_document_requires_active_project(server):
    """Delete document returns error when no project is active."""
    result = await server.handle_rag_delete_document("doc-1")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_delete_document_calls_client(server, mock_ragflow):
    """Delete document calls delete_document on the client."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"

    result = await server.handle_rag_delete_document("doc-1")
    assert result["deleted"] == "doc-1"
    mock_ragflow.delete_document.assert_awaited_once_with(
        dataset_id="ds-123",
        doc_id="doc-1",
    )


# ---------------------------------------------------------------------------
# Update metadata
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_metadata_requires_active_project(server):
    """Update metadata returns error when no project is active."""
    result = await server.handle_rag_update_metadata("doc-1", title="New Title")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_update_metadata_calls_client(server, mock_ragflow):
    """Update metadata calls update_document_metadata on the client."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"

    result = await server.handle_rag_update_metadata(
        "doc-1", title="Protein Folding", authors="Smith", year="2025"
    )
    assert result["updated"] == "doc-1"
    assert result["metadata"]["title"] == "Protein Folding"
    mock_ragflow.update_document_metadata.assert_awaited_once_with(
        dataset_id="ds-123",
        document_id="doc-1",
        metadata={"title": "Protein Folding", "authors": "Smith", "year": "2025"},
    )


# ---------------------------------------------------------------------------
# Citation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_citation_requires_active_project(server):
    """Citation returns error when no project is active."""
    result = await server.handle_rag_citation("doc-1")
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_citation_returns_formatted_citation(server, mock_ragflow):
    """Citation returns bibtex key and bibtex string for a document."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.list_documents.return_value = [
        {"id": "doc-1", "name": "smith2025.pdf", "metadata": {"authors": "Smith", "year": "2025", "title": "Folding"}},
    ]

    result = await server.handle_rag_citation("doc-1")
    assert result["document_id"] == "doc-1"
    assert "bibtex_key" in result
    assert "bibtex" in result


# ---------------------------------------------------------------------------
# Bibliography
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_bibliography_requires_active_project(server):
    """Bibliography returns error when no project is active."""
    result = await server.handle_rag_bibliography()
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_bibliography_generates_output(server, mock_ragflow):
    """Bibliography generates bibtex output from the active dataset."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.list_documents.return_value = [
        {"id": "doc-1", "name": "paper.pdf", "metadata": {}},
    ]

    result = await server.handle_rag_bibliography()
    assert "bibtex" in result
    assert result["document_count"] == 1


# ---------------------------------------------------------------------------
# Freeze project
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_freeze_project_not_found(server, mock_registry):
    """Freeze project returns error when project does not exist."""
    mock_registry.get_project.return_value = None
    result = await server.handle_rag_freeze_project("missing-project")
    assert result["error"] == "project_not_found"


@pytest.mark.asyncio
async def test_freeze_project_sets_frozen_status(server, mock_registry):
    """Freeze project updates status to frozen and deactivates if active."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_registry.get_project.return_value = {
        "name": "test-project",
        "dataset_id": "ds-123",
        "status": "active",
    }

    result = await server.handle_rag_freeze_project("test-project")
    assert result["status"] == "frozen"
    assert server._active_project is None
    assert server._active_dataset_id is None
    mock_registry.update_status.assert_called_with("test-project", "frozen")


# ---------------------------------------------------------------------------
# Thaw project
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_thaw_project_not_found(server, mock_registry):
    """Thaw project returns error when project does not exist."""
    mock_registry.get_project.return_value = None
    result = await server.handle_rag_thaw_project("missing-project")
    assert result["error"] == "project_not_found"


@pytest.mark.asyncio
async def test_thaw_project_activates_project(server, mock_registry):
    """Thaw project sets status to active and makes it the active project."""
    mock_registry.get_project.return_value = {
        "name": "frozen-project",
        "dataset_id": "ds-789",
        "status": "frozen",
    }

    result = await server.handle_rag_thaw_project("frozen-project")
    assert result["status"] == "active"
    assert server._active_project == "frozen-project"
    assert server._active_dataset_id == "ds-789"
    mock_registry.update_status.assert_called_with("frozen-project", "active")


# ---------------------------------------------------------------------------
# Close project
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_close_project_requires_active_project(server):
    """Close project returns error when no project is active."""
    result = await server.handle_rag_close_project()
    assert result["error"] == "no_active_project"


@pytest.mark.asyncio
async def test_close_project_archives_and_clears_active(server, mock_ragflow, mock_registry):
    """Close project archives the project and clears the active state."""
    server._active_project = "test-project"
    server._active_dataset_id = "ds-123"
    mock_ragflow.list_documents.return_value = []

    result = await server.handle_rag_close_project(delete_dataset=True)
    assert result["status"] == "closed"
    assert result["project"] == "test-project"
    assert server._active_project is None
    assert server._active_dataset_id is None
    mock_registry.update_status.assert_called_with("test-project", "closed")
    mock_ragflow.delete_dataset.assert_awaited_once_with("ds-123")
