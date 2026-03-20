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
