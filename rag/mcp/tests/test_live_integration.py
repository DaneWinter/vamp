"""Live integration tests against a real RAGFlow instance.

These tests are skipped by default. To run them:

    RAGFLOW_LIVE=1 pytest tests/test_live_integration.py -v

Requirements:
    - A running RAGFlow instance (default: http://localhost:9380)
    - API key in ~/.config/vamp/ragflow/.env  (RAGFLOW_API_KEY=...)
    - Optionally set RAGFLOW_BASE_URL to override the server URL

Test fixture files are read from:
    <repo-root>/tests/fixtures/rag/{test-paper.pdf,test-notes.md,test-data.csv}
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest
import pytest_asyncio

from vamp_rag_mcp import RAGFlowClient

# ---------------------------------------------------------------------------
# Skip guard
# ---------------------------------------------------------------------------

pytestmark = pytest.mark.skipif(
    os.environ.get("RAGFLOW_LIVE") != "1",
    reason="Set RAGFLOW_LIVE=1 to run live integration tests",
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FIXTURES_DIR = (
    Path(__file__).parent.parent.parent.parent / "tests" / "fixtures" / "rag"
)
ENV_FILE = Path.home() / ".config" / "vamp" / "ragflow" / ".env"
TEST_DATASET_NAME = "vamp-live-test-dataset"
PARSE_POLL_INTERVAL = 5  # seconds between polling for parse completion
PARSE_TIMEOUT = 120  # seconds to wait for all documents to finish parsing


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_env(path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE .env file."""
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def _fixture_path(name: str) -> Path:
    return FIXTURES_DIR / name


def _read_fixture(name: str) -> bytes | None:
    """Return fixture file bytes, or None if the file does not exist."""
    p = _fixture_path(name)
    if not p.exists():
        return None
    return p.read_bytes()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def event_loop():
    """Module-scoped event loop for all async tests in this module."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module")
def client():
    """RAGFlowClient reading config from ~/.config/vamp/ragflow/.env."""
    env = _load_env(ENV_FILE)
    api_key = env.get("RAGFLOW_API_KEY", os.environ.get("RAGFLOW_API_KEY", ""))
    base_url = env.get(
        "RAGFLOW_BASE_URL",
        os.environ.get("RAGFLOW_BASE_URL", "http://localhost:9380"),
    )
    return RAGFlowClient(base_url=base_url, api_key=api_key, timeout=60.0)


@pytest_asyncio.fixture(scope="module")
async def dataset(client):
    """Create a test dataset; yield it; delete it on teardown."""
    ds = await client.create_dataset(
        name=TEST_DATASET_NAME,
        chunk_method="naive",
        description="Vamp live integration test dataset — safe to delete",
    )
    yield ds
    # Teardown: delete the dataset (ignores errors so teardown never masks failures)
    try:
        await client.delete_dataset(ds["id"])
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Module-level state shared between sequential test classes
# ---------------------------------------------------------------------------

# Populated by TestLiveIngestion; consumed by TestLiveRetrieval and
# TestLiveDocumentManagement.
_ingested: dict[str, str] = {}  # label -> document_id


# ---------------------------------------------------------------------------
# TestLiveHealthCheck
# ---------------------------------------------------------------------------


class TestLiveHealthCheck:
    """Verify the RAGFlow server is reachable."""

    @pytest.mark.asyncio
    async def test_is_healthy(self, client):
        """is_healthy returns True for a live server."""
        result = await client.is_healthy()
        assert result is True, "RAGFlow server is not reachable"

    @pytest.mark.asyncio
    async def test_health_check(self, client):
        """health_check returns True for a live server."""
        result = await client.health_check()
        assert result is True, "RAGFlow server is not reachable"


# ---------------------------------------------------------------------------
# TestLiveDataset
# ---------------------------------------------------------------------------


class TestLiveDataset:
    """Verify dataset creation and listing against a live server."""

    @pytest.mark.asyncio
    async def test_create_dataset(self, dataset):
        """Dataset fixture creates a dataset with the expected name."""
        assert dataset["name"] == TEST_DATASET_NAME
        assert "id" in dataset

    @pytest.mark.asyncio
    async def test_list_datasets_includes_test(self, client, dataset):
        """list_datasets returns our test dataset."""
        datasets = await client.list_datasets()
        ids = [d["id"] for d in datasets]
        assert dataset["id"] in ids, (
            f"Test dataset {dataset['id']} not found in list_datasets result"
        )

    @pytest.mark.asyncio
    async def test_list_datasets_filtered_by_name(self, client, dataset):
        """list_datasets filtered by name returns only matching datasets."""
        datasets = await client.list_datasets(name=TEST_DATASET_NAME)
        assert any(d["id"] == dataset["id"] for d in datasets)

    @pytest.mark.asyncio
    async def test_get_dataset(self, client, dataset):
        """get_dataset retrieves our test dataset by ID."""
        fetched = await client.get_dataset(dataset["id"])
        assert fetched["id"] == dataset["id"]
        assert fetched["name"] == TEST_DATASET_NAME


# ---------------------------------------------------------------------------
# TestLiveIngestion
# ---------------------------------------------------------------------------


class TestLiveIngestion:
    """Upload documents and wait for RAGFlow to finish parsing them."""

    @pytest.mark.asyncio
    async def test_upload_pdf(self, client, dataset):
        """Upload a PDF fixture file."""
        content = _read_fixture("test-paper.pdf")
        if content is None:
            pytest.skip(f"Fixture file not found: {FIXTURES_DIR / 'test-paper.pdf'}")
        docs = await client.upload_document(
            dataset_id=dataset["id"],
            filename="test-paper.pdf",
            content=content,
            content_type="application/pdf",
        )
        assert len(docs) >= 1
        _ingested["pdf"] = docs[0]["id"]

    @pytest.mark.asyncio
    async def test_upload_markdown(self, client, dataset):
        """Upload a Markdown fixture file."""
        content = _read_fixture("test-notes.md")
        if content is None:
            pytest.skip(f"Fixture file not found: {FIXTURES_DIR / 'test-notes.md'}")
        docs = await client.upload_document(
            dataset_id=dataset["id"],
            filename="test-notes.md",
            content=content,
            content_type="text/markdown",
        )
        assert len(docs) >= 1
        _ingested["markdown"] = docs[0]["id"]

    @pytest.mark.asyncio
    async def test_upload_csv(self, client, dataset):
        """Upload a CSV fixture file."""
        content = _read_fixture("test-data.csv")
        if content is None:
            pytest.skip(f"Fixture file not found: {FIXTURES_DIR / 'test-data.csv'}")
        docs = await client.upload_document(
            dataset_id=dataset["id"],
            filename="test-data.csv",
            content=content,
            content_type="text/csv",
        )
        assert len(docs) >= 1
        _ingested["csv"] = docs[0]["id"]

    @pytest.mark.asyncio
    async def test_ingest_text(self, client, dataset):
        """Ingest raw text as a .txt document."""
        docs = await client.ingest_text(
            dataset_id=dataset["id"],
            text=(
                "Vamp is a terminal-native development environment for Claude Code. "
                "It creates a 2-panel tmux workspace with a Ratatui sidebar."
            ),
            source_label="vamp-description",
        )
        assert len(docs) >= 1
        _ingested["text"] = docs[0]["id"]

    @pytest.mark.asyncio
    async def test_wait_for_parsing(self, client, dataset):
        """Poll until all uploaded documents have finished parsing (up to 120s)."""
        if not _ingested:
            pytest.skip("No documents were ingested; skipping parse wait")

        deadline = time.monotonic() + PARSE_TIMEOUT
        while time.monotonic() < deadline:
            docs = await client.list_documents(dataset_id=dataset["id"])
            pending = [
                d for d in docs
                if d.get("run") not in ("DONE", "CANCEL", "FAIL")
            ]
            if not pending:
                break
            await asyncio.sleep(PARSE_POLL_INTERVAL)
        else:
            pending_names = [d.get("name") for d in pending]
            pytest.fail(
                f"Documents still parsing after {PARSE_TIMEOUT}s: {pending_names}"
            )

    @pytest.mark.asyncio
    async def test_list_documents_verify_count(self, client, dataset):
        """list_documents returns the expected number of uploaded documents."""
        docs = await client.list_documents(dataset_id=dataset["id"])
        expected = len(_ingested)
        assert len(docs) >= expected, (
            f"Expected at least {expected} documents, got {len(docs)}"
        )


# ---------------------------------------------------------------------------
# TestLiveRetrieval
# ---------------------------------------------------------------------------


class TestLiveRetrieval:
    """Query and chunk retrieval against the live dataset."""

    @pytest.mark.asyncio
    async def test_query(self, client, dataset):
        """query returns a result dict with chunks and total."""
        if not _ingested:
            pytest.skip("No documents ingested; skipping retrieval test")
        result = await client.query(
            question="What is Vamp?",
            dataset_ids=[dataset["id"]],
            similarity_threshold=0.1,
            top_k=10,
        )
        assert "chunks" in result
        assert "total" in result
        assert isinstance(result["chunks"], list)

    @pytest.mark.asyncio
    async def test_query_document(self, client, dataset):
        """query_document scopes retrieval to a single document."""
        doc_id = _ingested.get("text")
        if not doc_id:
            pytest.skip("Text document was not ingested; skipping query_document test")
        result = await client.query_document(
            question="tmux workspace",
            dataset_id=dataset["id"],
            document_id=doc_id,
            similarity_threshold=0.1,
            top_k=10,
        )
        assert "chunks" in result

    @pytest.mark.asyncio
    async def test_get_chunk(self, client, dataset):
        """get_chunk retrieves an individual chunk by ID."""
        doc_id = _ingested.get("text")
        if not doc_id:
            pytest.skip("Text document was not ingested; skipping get_chunk test")

        # First get a chunk ID via list_chunks
        data = await client.list_chunks(
            dataset_id=dataset["id"],
            document_id=doc_id,
        )
        chunks = data.get("chunks", [])
        if not chunks:
            pytest.skip("No chunks available yet for the text document")

        chunk_id = chunks[0]["id"]
        chunk = await client.get_chunk(
            dataset_id=dataset["id"],
            document_id=doc_id,
            chunk_id=chunk_id,
        )
        assert chunk["id"] == chunk_id


# ---------------------------------------------------------------------------
# TestLiveDocumentManagement
# ---------------------------------------------------------------------------


class TestLiveDocumentManagement:
    """Update metadata and delete individual documents."""

    @pytest.mark.asyncio
    async def test_update_metadata(self, client, dataset):
        """update_document_metadata updates fields without error."""
        doc_id = _ingested.get("text")
        if not doc_id:
            pytest.skip("Text document was not ingested; skipping update_metadata test")
        # Should not raise
        await client.update_document_metadata(
            dataset_id=dataset["id"],
            document_id=doc_id,
            metadata={"title": "Vamp Description (updated)", "year": 2026},
        )

    @pytest.mark.asyncio
    async def test_delete_document(self, client, dataset):
        """delete_document removes a document and list_documents count drops."""
        doc_id = _ingested.get("text")
        if not doc_id:
            pytest.skip("Text document was not ingested; skipping delete_document test")

        before = await client.list_documents(dataset_id=dataset["id"])
        before_count = len(before)

        await client.delete_document(dataset_id=dataset["id"], doc_id=doc_id)
        _ingested.pop("text", None)

        after = await client.list_documents(dataset_id=dataset["id"])
        assert len(after) == before_count - 1, (
            f"Expected document count to drop from {before_count} to "
            f"{before_count - 1}, got {len(after)}"
        )
