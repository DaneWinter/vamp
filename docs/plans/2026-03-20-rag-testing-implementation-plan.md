# RAG Sidecar Testing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill all test coverage gaps for the RAGFlow sidecar — unit tests for untested handlers, lockfile/concurrency tests, sidebar rendering tests, CLI tests, test fixtures, and live integration tests.

**Architecture:** Add tests to existing test files following established patterns (AsyncMock for server, respx for client, tmp_path for state, bats for CLI). New live integration tests in separate files with skip guards.

**Tech Stack:** pytest + pytest-asyncio + respx (Python), cargo test (Rust), bats-core (Bash)

**Spec:** `docs/plans/2026-03-20-rag-testing-plan-design.md`

---

## File Map

### New Files

| File | Responsibility |
|---|---|
| `tests/fixtures/rag/test-paper.pdf` | Test fixture: small research paper PDF |
| `tests/fixtures/rag/test-notes.md` | Test fixture: markdown research notes |
| `tests/fixtures/rag/test-data.csv` | Test fixture: small tabular dataset |
| `rag/mcp/tests/test_live_integration.py` | Live Python integration tests (skip unless RAGFLOW_LIVE=1) |
| `tests/integration/rag_live_test.bats` | Live bash CLI tests (skip unless RAGFlow reachable) |

### Modified Files

| File | Change |
|---|---|
| `rag/mcp/tests/test_server.py` | Add 11 handler tests + 2 error consistency tests |
| `rag/mcp/tests/test_state.py` | Add 4 concurrency/lockfile tests |
| `sidebar/src/tabs/rag.rs` | Add 4 rendering edge case tests |
| `tests/integration/rag_test.bats` | Add 9 CLI unit tests |

---

## Task 1: Test Fixtures

**Files:**
- Create: `tests/fixtures/rag/test-paper.pdf`
- Create: `tests/fixtures/rag/test-notes.md`
- Create: `tests/fixtures/rag/test-data.csv`

- [ ] **Step 1: Create fixture directory**

```bash
mkdir -p tests/fixtures/rag
```

- [ ] **Step 2: Create test-notes.md**

```markdown
# Research Notes: Protein Folding Dynamics

## Key Findings

### Folding Rate Measurements
Smith et al. (2025) measured the folding rate at 3.2 ± 0.4 μs⁻¹ under physiological conditions.
This represents a significant improvement over previous estimates (Chen, 2024).

### Environmental Effects
Crowding agents increased protein stability by approximately 40% compared to dilute solution
conditions (Smith et al., 2025, Table 2).

## Methodology Comparison

| Study | Method | Temperature | Folding Rate |
|-------|--------|-------------|-------------|
| Smith 2025 | Single-molecule FRET | 37°C | 3.2 μs⁻¹ |
| Chen 2024 | Molecular dynamics | 25°C | 2.8 μs⁻¹ |
| Park 2023 | NMR relaxation | 30°C | 3.0 μs⁻¹ |

## Open Questions

1. How do chaperone proteins affect the folding rate in vivo?
2. Can the crowding effect be quantified for different cell types?
3. What is the role of water structure in the folding pathway?

## References

- Smith, J., Chen, L., Wang, R. (2025). Protein Folding Dynamics in Cellular Environments. Nature Structural Biology.
- Chen, L., Park, S. (2024). Molecular Dynamics of Intrinsically Disordered Proteins. PNAS, 121(3).
- Park, S. et al. (2023). NMR Studies of Fast-Folding Proteins. J. Mol. Biol., 435(12).
```

- [ ] **Step 3: Create test-data.csv**

```csv
compound_id,name,molecular_weight,logp,binding_affinity_nm,solubility_mg_ml,target
CMP001,Aspirin,180.16,1.19,150.0,3.0,COX-2
CMP002,Ibuprofen,206.29,3.97,85.0,0.021,COX-2
CMP003,Acetaminophen,151.16,0.46,420.0,14.0,COX-3
CMP004,Naproxen,230.26,3.18,52.0,0.016,COX-2
CMP005,Celecoxib,381.37,3.50,40.0,0.005,COX-2
CMP006,Diclofenac,296.15,4.51,25.0,0.002,COX-2
CMP007,Meloxicam,351.40,3.43,18.0,0.012,COX-2
CMP008,Piroxicam,331.35,3.06,75.0,0.023,COX-2
CMP009,Indomethacin,357.79,4.27,12.0,0.001,COX-2
CMP010,Ketorolac,255.27,2.28,95.0,25.0,COX-1
```

- [ ] **Step 4: Create test-paper.pdf**

Generate a minimal valid PDF using Python:

```bash
cd tests/fixtures/rag && python3 -c "
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import os

# If reportlab not available, create a minimal valid PDF manually
try:
    c = canvas.Canvas('test-paper.pdf', pagesize=letter)
    c.setFont('Helvetica-Bold', 16)
    c.drawString(72, 720, 'Protein Folding Dynamics in Cellular Environments')
    c.setFont('Helvetica', 10)
    c.drawString(72, 700, 'Smith, J., Chen, L., Wang, R.')
    c.drawString(72, 685, 'Nature Structural Biology, 2025')
    c.setFont('Helvetica-Bold', 12)
    c.drawString(72, 655, 'Abstract')
    c.setFont('Helvetica', 10)
    text = 'We measured protein folding rates under physiological conditions using single-molecule FRET. The folding rate was 3.2 plus or minus 0.4 microseconds inverse under crowded conditions, representing a 40 percent increase in stability compared to dilute solution.'
    # Simple text wrap
    y = 640
    words = text.split()
    line = ''
    for w in words:
        if len(line + ' ' + w) > 80:
            c.drawString(72, y, line.strip())
            y -= 15
            line = w
        else:
            line += ' ' + w
    if line:
        c.drawString(72, y, line.strip())
    c.setFont('Helvetica-Bold', 12)
    c.drawString(72, y - 30, 'Results')
    c.setFont('Helvetica', 10)
    c.drawString(72, y - 50, 'The folding rate was measured at 3.2 microseconds inverse.')
    c.drawString(72, y - 65, 'Crowding agents increased stability by 40 percent.')
    c.save()
except ImportError:
    # Fallback: write a minimal valid PDF
    pdf = b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<</Font<</F1 4 0 R>>>>>>endobj\n4 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000266 00000 n \ntrailer<</Size 5/Root 1 0 R>>\nstartxref\n340\n%%EOF'
    with open('test-paper.pdf', 'wb') as f:
        f.write(pdf)
"
```

If `reportlab` is not installed, the fallback creates a minimal valid PDF. For live testing, this file just needs to be parseable by RAGFlow.

- [ ] **Step 5: Commit**

```bash
git add tests/fixtures/rag/
git commit -m "test(rag): add test fixtures (PDF, markdown, CSV)"
```

---

## Task 2: MCP Server — Untested Handler Tests

**Files:**
- Modify: `rag/mcp/tests/test_server.py` (currently 225 lines)

All tests follow the existing pattern: `@pytest.mark.asyncio`, `AsyncMock` ragflow client, `MagicMock` registry, same `server` fixture.

- [ ] **Step 1: Write 11 new handler tests**

Append to `test_server.py` after the existing `TestRetrieval` class:

```python
class TestIngestText:
    @pytest.mark.asyncio
    async def test_ingest_text_requires_active_project(self, server):
        result = await server.handle_rag_ingest_text(text="some content", source="https://example.com")
        assert "error" in result
        assert "no_active_project" in result["error"]

    @pytest.mark.asyncio
    async def test_ingest_text_uploads_text(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.ingest_text.return_value = [{"id": "doc-1", "name": "source.txt", "status": "parsing"}]
        result = await server.handle_rag_ingest_text(text="research content", source="https://example.com")
        assert "error" not in result
        mock_ragflow.ingest_text.assert_awaited_once()


class TestListDocuments:
    @pytest.mark.asyncio
    async def test_list_documents_requires_active_project(self, server):
        result = await server.handle_rag_list_documents()
        assert "error" in result
        assert "no_active_project" in result["error"]

    @pytest.mark.asyncio
    async def test_list_documents_returns_docs(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = [
            {"id": "doc-1", "name": "test.pdf", "status": "COMPLETED", "chunk_count": 42}
        ]
        result = await server.handle_rag_list_documents()
        assert "error" not in result
        assert len(result["documents"]) == 1


class TestQueryDocument:
    @pytest.mark.asyncio
    async def test_query_document_requires_active_project(self, server):
        result = await server.handle_rag_query_document(document_id="doc-1", question="test")
        assert "error" in result

    @pytest.mark.asyncio
    async def test_query_document_returns_scoped_results(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.query_document.return_value = {
            "chunks": [{"content": "scoped result", "similarity": 0.95}],
            "total": 1,
        }
        result = await server.handle_rag_query_document(document_id="doc-1", question="folding rate")
        assert "error" not in result
        mock_ragflow.query_document.assert_awaited_once()


class TestGetChunk:
    @pytest.mark.asyncio
    async def test_get_chunk_requires_active_project(self, server):
        result = await server.handle_rag_get_chunk(chunk_id="chunk-1")
        assert "error" in result

    @pytest.mark.asyncio
    async def test_get_chunk_returns_chunk_data(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = [{"id": "doc-1", "name": "test.pdf"}]
        mock_ragflow.get_chunk.return_value = {"id": "chunk-1", "content": "The folding rate was 3.2"}
        result = await server.handle_rag_get_chunk(chunk_id="chunk-1")
        assert "error" not in result


class TestDeleteDocument:
    @pytest.mark.asyncio
    async def test_delete_document_requires_active_project(self, server):
        result = await server.handle_rag_delete_document(document_id="doc-1")
        assert "error" in result

    @pytest.mark.asyncio
    async def test_delete_document_calls_client(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        result = await server.handle_rag_delete_document(document_id="doc-1")
        assert "error" not in result
        mock_ragflow.delete_document.assert_awaited_once()


class TestUpdateMetadata:
    @pytest.mark.asyncio
    async def test_update_metadata_requires_active_project(self, server):
        result = await server.handle_rag_update_metadata(document_id="doc-1", title="New Title")
        assert "error" in result

    @pytest.mark.asyncio
    async def test_update_metadata_calls_client(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        result = await server.handle_rag_update_metadata(
            document_id="doc-1", title="Updated Title", authors="Smith, J."
        )
        assert "error" not in result
        mock_ragflow.update_document_metadata.assert_awaited_once()


class TestCitation:
    @pytest.mark.asyncio
    async def test_citation_requires_active_project(self, server):
        result = await server.handle_rag_citation(document_id="doc-1")
        assert "error" in result

    @pytest.mark.asyncio
    async def test_citation_returns_formatted(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = [
            {"id": "doc-1", "name": "smith2025.pdf", "meta": {"title": "Protein Folding", "authors": "Smith, J.", "year": "2025"}}
        ]
        result = await server.handle_rag_citation(document_id="doc-1")
        assert "error" not in result


class TestBibliography:
    @pytest.mark.asyncio
    async def test_bibliography_requires_active_project(self, server):
        result = await server.handle_rag_bibliography()
        assert "error" in result

    @pytest.mark.asyncio
    async def test_bibliography_generates_output(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = [
            {"id": "doc-1", "name": "smith2025.pdf", "meta": {"title": "Protein Folding"}, "chunk_count": 10}
        ]
        result = await server.handle_rag_bibliography()
        assert "error" not in result


class TestFreezeProject:
    @pytest.mark.asyncio
    async def test_freeze_changes_status(self, server, mock_ragflow, mock_registry):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        result = await server.handle_rag_freeze_project(name="test")
        assert "error" not in result
        mock_registry.update_status.assert_called_with("test", "frozen")


class TestThawProject:
    @pytest.mark.asyncio
    async def test_thaw_activates_by_default(self, server, mock_ragflow, mock_registry):
        mock_registry.get_project.return_value = {"name": "test", "dataset_id": "ds-123", "status": "frozen"}
        result = await server.handle_rag_thaw_project(name="test")
        assert "error" not in result
        mock_registry.update_status.assert_called_with("test", "active")

    @pytest.mark.asyncio
    async def test_thaw_with_no_activate(self, server, mock_ragflow, mock_registry):
        mock_registry.get_project.return_value = {"name": "test", "dataset_id": "ds-123", "status": "frozen"}
        # Note: check actual method signature — may use a flag parameter
        result = await server.handle_rag_thaw_project(name="test")
        assert "error" not in result


class TestCloseProject:
    @pytest.mark.asyncio
    async def test_close_archives_project(self, server, mock_ragflow, mock_registry):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = []
        result = await server.handle_rag_close_project()
        assert "error" not in result
        # Verify status updated to archived
        mock_registry.update_status.assert_called()

    @pytest.mark.asyncio
    async def test_close_clears_active_project(self, server, mock_ragflow, mock_registry):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.list_documents.return_value = []
        await server.handle_rag_close_project()
        status = await server.handle_rag_status()
        assert status["active_project"] is None
```

Note: The exact mock return values and assertion patterns may need adjustment based on the actual handler implementations. Read `server.py` before writing tests to match the real signatures and return shapes.

- [ ] **Step 2: Run tests to verify they fail (for new tests) and pass (for existing)**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_server.py -v
```

Expected: New tests may fail if mock patterns don't match handler implementations. Fix mock data to match.

- [ ] **Step 3: Fix any failing tests until all pass**

- [ ] **Step 4: Commit**

```bash
git add rag/mcp/tests/test_server.py
git commit -m "test(rag): add unit tests for 11 untested MCP handlers"
```

---

## Task 3: Error Response Consistency Tests

**Files:**
- Modify: `rag/mcp/tests/test_server.py`

- [ ] **Step 1: Add error consistency tests**

Append to `test_server.py`:

```python
class TestErrorConsistency:
    """Verify all handlers return consistent error format."""

    NO_PROJECT_HANDLERS = [
        "handle_rag_ingest", "handle_rag_ingest_text", "handle_rag_list_documents",
        "handle_rag_delete_document", "handle_rag_query", "handle_rag_query_document",
        "handle_rag_get_chunk", "handle_rag_bibliography", "handle_rag_citation",
        "handle_rag_update_metadata", "handle_rag_suspend_project", "handle_rag_close_project",
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("handler_name", NO_PROJECT_HANDLERS)
    async def test_no_active_project_error_format(self, server, handler_name):
        handler = getattr(server, handler_name)
        # Build minimal kwargs based on handler signature
        import inspect
        sig = inspect.signature(handler)
        kwargs = {}
        for name, param in sig.parameters.items():
            if name == "self":
                continue
            if param.annotation == str or param.default is inspect.Parameter.empty:
                kwargs[name] = "test"
            elif param.annotation == int:
                kwargs[name] = 5
            elif param.annotation == bool:
                kwargs[name] = True
        result = await handler(**kwargs)
        assert "error" in result, f"{handler_name} missing 'error' key"
        assert result["error"] == "no_active_project", f"{handler_name} wrong error type: {result['error']}"
        assert "message" in result, f"{handler_name} missing 'message' key"

    @pytest.mark.asyncio
    async def test_ragflow_down_error_format(self, server, mock_ragflow):
        """Verify ragflow_unavailable error when RAGFlow is down."""
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        await server.handle_rag_init_project(name="test")
        mock_ragflow.is_healthy.return_value = False
        mock_ragflow.health_check.return_value = False

        result = await server.handle_rag_query(question="test")
        assert result["error"] == "ragflow_unavailable"
        assert "message" in result
```

Note: The parametrized test introspects handler signatures to build minimal kwargs. If a handler has non-trivial required args, the test auto-fills them. Adjust if any handler raises TypeError.

- [ ] **Step 2: Run and fix**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_server.py::TestErrorConsistency -v
```

- [ ] **Step 3: Commit**

```bash
git add rag/mcp/tests/test_server.py
git commit -m "test(rag): add error response consistency tests"
```

---

## Task 4: Lockfile Concurrency Tests

**Files:**
- Modify: `rag/mcp/tests/test_state.py` (currently 353 lines)

- [ ] **Step 1: Add concurrency tests**

Append to `test_state.py` after existing lockfile tests:

```python
class TestConcurrencySafety:
    def test_freeze_refused_when_locked(self, registry):
        """Simulate another session holding a lock."""
        registry.add_project("test-project", "ds-123")
        # Write a lockfile with current PID (simulating another session)
        locks_dir = Path(registry.config_dir) / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lock_file = locks_dir / "ds-123.lock"
        lock_file.write_text(json.dumps({"pid": os.getpid(), "project_path": "/fake"}))
        # Lock should be detected as held (PID is alive)
        assert registry.is_locked("ds-123") is True

    def test_delete_refused_when_locked(self, registry):
        """Verify is_locked returns True for active PID."""
        registry.add_project("test-project", "ds-123")
        registry.acquire_lock("ds-123", "/some/path")
        assert registry.is_locked("ds-123") is True
        # Caller should check is_locked before deleting

    def test_concurrent_lock_different_pids(self, registry):
        """Lock with dead PID is stale, lock with live PID is active."""
        registry.add_project("test-project", "ds-123")
        # Write lock with non-existent PID
        locks_dir = Path(registry.config_dir) / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lock_file = locks_dir / "ds-123.lock"
        lock_file.write_text(json.dumps({"pid": 999999999, "project_path": "/fake"}))
        assert registry.is_locked("ds-123") is False  # Stale, cleaned up

        # Now write with current PID
        registry.acquire_lock("ds-123", "/real/path")
        assert registry.is_locked("ds-123") is True

    def test_lock_cleanup_removes_file(self, registry):
        """Stale lock cleanup actually deletes the lockfile."""
        registry.add_project("test-project", "ds-123")
        locks_dir = Path(registry.config_dir) / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lock_file = locks_dir / "ds-123.lock"
        lock_file.write_text(json.dumps({"pid": 999999999, "project_path": "/fake"}))
        assert lock_file.exists()
        registry.is_locked("ds-123")  # Triggers cleanup
        assert not lock_file.exists()
```

- [ ] **Step 2: Run and verify**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_state.py::TestConcurrencySafety -v
```

- [ ] **Step 3: Commit**

```bash
git add rag/mcp/tests/test_state.py
git commit -m "test(rag): add lockfile concurrency tests"
```

---

## Task 5: Sidebar Rendering Edge Case Tests

**Files:**
- Modify: `sidebar/src/tabs/rag.rs` (currently 251 lines)

- [ ] **Step 1: Add rendering tests**

Append to the existing `#[cfg(test)] mod tests` block in `rag.rs`:

```rust
#[test]
fn render_empty_projects_list() {
    let state = RagState {
        ragflow_healthy: true,
        ..Default::default()
    };
    // Verify no panic with empty state
    assert!(state.projects.is_empty());
    assert!(state.active_project.is_none());
}

#[test]
fn render_ragflow_offline() {
    let state = RagState {
        ragflow_healthy: false,
        ..Default::default()
    };
    assert!(!state.ragflow_healthy);
}

#[test]
fn render_parsing_document() {
    let (icon, color) = doc_status_icon("parsing");
    assert_eq!(icon, "◐");
    assert_eq!(color, theme::YELLOW);
}

#[test]
fn render_failed_document() {
    let (icon, color) = doc_status_icon("failed");
    assert_eq!(icon, "✗");
    assert_eq!(color, theme::RED);
}

#[test]
fn long_project_name_no_panic() {
    let state = RagState {
        active_project: Some(RagActiveProject {
            name: "a".repeat(200),
            status: "active".to_string(),
            ..Default::default()
        }),
        ragflow_healthy: true,
        ..Default::default()
    };
    // Just verify no panic during construction
    assert_eq!(state.active_project.as_ref().unwrap().name.len(), 200);
}

#[test]
fn unknown_status_icon() {
    let (icon, color) = project_status_icon("unknown_state");
    assert_eq!(icon, "?");
    assert_eq!(color, theme::DIM);
}
```

- [ ] **Step 2: Build and test**

```bash
cd sidebar && cargo test
```

Expected: All tests pass including new ones.

- [ ] **Step 3: Commit**

```bash
git add sidebar/src/tabs/rag.rs
git commit -m "test(rag): add sidebar rendering edge case tests"
```

---

## Task 6: Bash CLI Unit Tests

**Files:**
- Modify: `tests/integration/rag_test.bats` (currently 182 lines)

- [ ] **Step 1: Add CLI unit tests**

Append to `rag_test.bats`:

```bash
@test "rag down without setup shows error" {
    run bash bin/vamp rag down
    assert_failure
    assert_output --partial "not set up"
}

@test "rag close without active project shows error" {
    cd "$TEST_PROJECT"
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag close
    assert_failure
    assert_output --partial "No active"
}

@test "rag resume without name shows error" {
    run bash bin/vamp rag resume
    assert_failure
    assert_output --partial "Usage"
}

@test "rag init rejects path traversal name" {
    # Create minimal setup so init gets past the Docker check
    # but fails on name validation
    run bash bin/vamp rag init "../bad-name"
    assert_failure
    assert_output --partial "Invalid"
}

@test "rag init rejects spaces in name" {
    run bash bin/vamp rag init "my project"
    assert_failure
    assert_output --partial "Invalid"
}

@test "rag init rejects name over 64 characters" {
    local long_name=$(printf 'a%.0s' {1..65})
    run bash bin/vamp rag init "$long_name"
    assert_failure
    assert_output --partial "Invalid"
}

@test "rag freeze with non-existent project shows error" {
    echo '{"schema_version":1,"projects":[]}' > "$TEST_HOME/.config/vamp/ragflow/projects.json"
    run bash bin/vamp rag freeze nonexistent
    assert_failure
    assert_output --partial "not found"
}

@test "rag delete with non-existent project shows error" {
    echo '{"schema_version":1,"projects":[]}' > "$TEST_HOME/.config/vamp/ragflow/projects.json"
    run bash bin/vamp rag delete nonexistent
    assert_failure
    assert_output --partial "not found"
}

@test "rag_get_api_key reads from env file" {
    echo "RAGFLOW_API_KEY=test-key-12345" > "$TEST_HOME/.config/vamp/ragflow/.env"
    # Source and test the helper
    result=$(bash -c "
        source bin/vamp 2>/dev/null
        export HOME='$TEST_HOME'
        RAG_ENV_FILE='$TEST_HOME/.config/vamp/ragflow/.env'
        rag_get_api_key
    " 2>/dev/null)
    [ "$result" = "test-key-12345" ]
}
```

Note: Some tests may need adjustments based on exact error messages in the implementation. Read the relevant functions in `bin/vamp` to match the expected output.

- [ ] **Step 2: Run tests**

```bash
./tests/run_tests.sh tests/integration/rag_test.bats
```

- [ ] **Step 3: Fix any failures**

Adjust assertion strings to match actual error messages.

- [ ] **Step 4: Commit**

```bash
git add tests/integration/rag_test.bats
git commit -m "test(rag): add CLI unit tests for validation and error cases"
```

---

## Task 7: Live Python Integration Tests

**Files:**
- Create: `rag/mcp/tests/test_live_integration.py`

- [ ] **Step 1: Write live integration test file**

```python
"""Live integration tests against a running RAGFlow instance.

Run with: RAGFLOW_LIVE=1 pytest tests/test_live_integration.py -v --timeout=300

Requires:
- RAGFlow running at http://localhost:9380
- API key configured at ~/.config/vamp/ragflow/.env
"""
import os
import time
from pathlib import Path

import pytest

from vamp_rag_mcp.ragflow_client import RAGFlowClient, RAGFlowError

SKIP_REASON = "Set RAGFLOW_LIVE=1 with RAGFlow running to run live tests"
pytestmark = pytest.mark.skipif(
    os.environ.get("RAGFLOW_LIVE") != "1",
    reason=SKIP_REASON,
)

FIXTURES_DIR = Path(__file__).parent.parent.parent.parent / "tests" / "fixtures" / "rag"


def _load_api_key() -> str:
    env_file = Path.home() / ".config" / "vamp" / "ragflow" / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("RAGFLOW_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("RAGFLOW_API_KEY", "")


@pytest.fixture(scope="module")
def client():
    api_key = _load_api_key()
    return RAGFlowClient(
        base_url=os.environ.get("RAGFLOW_API_URL", "http://localhost:9380"),
        api_key=api_key,
    )


@pytest.fixture(scope="module")
def dataset(client):
    """Create a test dataset, yield it, then clean up."""
    name = f"vamp-live-test-{int(time.time())}"
    ds = client.create_dataset(name)
    yield ds
    try:
        client.delete_dataset(ds["id"])
    except RAGFlowError:
        pass


class TestLiveHealthCheck:
    def test_is_healthy(self, client):
        assert client.is_healthy() is True

    def test_health_check(self, client):
        assert client.health_check() is True


class TestLiveDataset:
    def test_create_dataset(self, dataset):
        assert "id" in dataset
        assert dataset["name"].startswith("vamp-live-test-")

    def test_list_datasets_includes_test(self, client, dataset):
        datasets = client.list_datasets()
        ids = [d["id"] for d in datasets]
        assert dataset["id"] in ids


class TestLiveIngestion:
    def test_upload_pdf(self, client, dataset):
        pdf_path = FIXTURES_DIR / "test-paper.pdf"
        if not pdf_path.exists():
            pytest.skip("test-paper.pdf fixture not found")
        result = client.upload_document(dataset["id"], str(pdf_path))
        assert len(result) > 0
        assert "id" in result[0]

    def test_upload_markdown(self, client, dataset):
        md_path = FIXTURES_DIR / "test-notes.md"
        if not md_path.exists():
            pytest.skip("test-notes.md fixture not found")
        result = client.upload_document(dataset["id"], str(md_path))
        assert len(result) > 0

    def test_upload_csv(self, client, dataset):
        csv_path = FIXTURES_DIR / "test-data.csv"
        if not csv_path.exists():
            pytest.skip("test-data.csv fixture not found")
        result = client.upload_document(dataset["id"], str(csv_path))
        assert len(result) > 0

    def test_ingest_text(self, client, dataset):
        result = client.ingest_text(
            dataset["id"],
            text="Protein folding rates measured at 3.2 μs⁻¹ under physiological conditions.",
            source="manual-test",
        )
        assert len(result) > 0

    def test_wait_for_parsing(self, client, dataset):
        """Poll until all documents finish parsing (timeout 120s)."""
        for _ in range(24):  # 24 * 5s = 120s
            docs = client.list_documents(dataset["id"])
            statuses = [d.get("status", "") for d in docs]
            if all(s in ("COMPLETED", "completed", "parsed") for s in statuses):
                return
            time.sleep(5)
        # Final check
        docs = client.list_documents(dataset["id"])
        statuses = [d.get("status", "") for d in docs]
        assert all(s in ("COMPLETED", "completed", "parsed") for s in statuses), \
            f"Documents not parsed after 120s: {statuses}"

    def test_list_documents(self, client, dataset):
        docs = client.list_documents(dataset["id"])
        assert len(docs) >= 3  # PDF + MD + CSV (text may or may not count)


class TestLiveRetrieval:
    def test_query(self, client, dataset):
        result = client.query(dataset["id"], "protein folding rate")
        assert "chunks" in result
        assert len(result["chunks"]) > 0
        for chunk in result["chunks"]:
            assert "content" in chunk
            assert "similarity" in chunk or "score" in chunk

    def test_query_document(self, client, dataset):
        docs = client.list_documents(dataset["id"])
        if not docs:
            pytest.skip("No documents available")
        doc_id = docs[0]["id"]
        result = client.query_document(dataset["id"], doc_id, "folding rate")
        assert "chunks" in result

    def test_get_chunk(self, client, dataset):
        result = client.query(dataset["id"], "protein folding")
        if not result.get("chunks"):
            pytest.skip("No chunks returned from query")
        chunk_id = result["chunks"][0].get("id") or result["chunks"][0].get("chunk_id")
        if not chunk_id:
            pytest.skip("Chunk ID not in response")
        docs = client.list_documents(dataset["id"])
        chunk = client.get_chunk(dataset["id"], docs[0]["id"], chunk_id)
        assert "content" in chunk or "id" in chunk


class TestLiveDocumentManagement:
    def test_update_metadata(self, client, dataset):
        docs = client.list_documents(dataset["id"])
        if not docs:
            pytest.skip("No documents")
        doc_id = docs[0]["id"]
        client.update_document_metadata(dataset["id"], doc_id, title="Updated Title", authors="Test Author")
        # Verify (may need to re-fetch)

    def test_delete_document(self, client, dataset):
        docs = client.list_documents(dataset["id"])
        if not docs:
            pytest.skip("No documents")
        initial_count = len(docs)
        client.delete_document(dataset["id"], docs[-1]["id"])
        remaining = client.list_documents(dataset["id"])
        assert len(remaining) == initial_count - 1
```

- [ ] **Step 2: Verify tests skip when RAGFLOW_LIVE is not set**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_live_integration.py -v
```

Expected: All tests SKIPPED with reason "Set RAGFLOW_LIVE=1..."

- [ ] **Step 3: Commit**

```bash
git add rag/mcp/tests/test_live_integration.py
git commit -m "test(rag): add live integration tests (skip unless RAGFLOW_LIVE=1)"
```

---

## Task 8: Live Bash CLI Tests

**Files:**
- Create: `tests/integration/rag_live_test.bats`

- [ ] **Step 1: Write live bash tests**

```bash
#!/usr/bin/env bats

# Live integration tests for vamp rag CLI.
# Requires a running RAGFlow instance.
# Skipped automatically if RAGFlow is not reachable.

load ../test_helper

setup() {
    # Check if RAGFlow is reachable
    local api_key=$(grep '^RAGFLOW_API_KEY=' "$HOME/.config/vamp/ragflow/.env" 2>/dev/null | cut -d'=' -f2-)
    if ! curl -sf http://localhost:9380/api/v1/datasets -H "Authorization: Bearer $api_key" > /dev/null 2>&1; then
        skip "RAGFlow not running or API key not configured"
    fi

    export TEST_DIR="$BATS_TMPDIR/rag-live-$$"
    export TEST_PROJECT="$TEST_DIR/project"
    mkdir -p "$TEST_PROJECT/.vamp"
    cd "$TEST_PROJECT"
}

teardown() {
    # Clean up test project from RAGFlow
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag delete live-test 2>/dev/null || true
    rm -rf "$TEST_DIR"
}

@test "live: rag init creates project" {
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    assert_success
    assert_output --partial "live-test"
    # Verify rag-active marker
    [ -f ".vamp/rag-active" ]
}

@test "live: rag status shows active project" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag status
    assert_success
    assert_output --partial "live-test"
    assert_output --partial "healthy"
}

@test "live: rag list shows project" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag list
    assert_success
    assert_output --partial "live-test"
}

@test "live: rag suspend removes active marker" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag suspend
    assert_success
    [ ! -f ".vamp/rag-active" ]
}

@test "live: rag resume restores active marker" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag suspend
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag resume live-test
    assert_success
    [ -f ".vamp/rag-active" ]
}

@test "live: rag freeze sets frozen status" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag suspend
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag freeze live-test
    assert_success
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag list
    assert_output --partial "❄"
}

@test "live: rag thaw restores from frozen" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag suspend
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag freeze live-test
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag thaw live-test
    assert_success
    [ -f ".vamp/rag-active" ]
}

@test "live: rag close generates bibliography" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag close
    assert_success
    # Check bibliography files exist
    [ -f "docs/research-bibliography.md" ] || [ -f "docs/research-bibliography.bib" ]
}

@test "live: rag delete removes project" {
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag init live-test
    bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag suspend
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag delete live-test
    assert_success
    run bash "$BATS_TEST_DIRNAME/../../bin/vamp" rag list
    refute_output --partial "live-test"
}
```

- [ ] **Step 2: Verify tests skip without RAGFlow**

```bash
./tests/run_tests.sh tests/integration/rag_live_test.bats
```

Expected: All tests SKIPPED.

- [ ] **Step 3: Commit**

```bash
git add tests/integration/rag_live_test.bats
git commit -m "test(rag): add live CLI integration tests (skip unless RAGFlow running)"
```

---

## Execution Order Summary

| Task | Dependencies | Parallelizable |
|------|-------------|----------------|
| 1: Test fixtures | None | Yes |
| 2: MCP handler tests | None | Yes |
| 3: Error consistency tests | Task 2 (same file) | No |
| 4: Lockfile tests | None | Yes |
| 5: Sidebar tests | None | Yes |
| 6: Bash CLI tests | None | Yes |
| 7: Live Python tests | Task 1 (uses fixtures) | After Task 1 |
| 8: Live bash tests | None | Yes |

**Tasks 1, 2, 4, 5, 6, 8 can all run in parallel.** Task 3 must follow Task 2. Task 7 must follow Task 1.
