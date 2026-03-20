# RAGFlow Sidecar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a persistent, local RAGFlow-based RAG system to vamp, exposed via custom MCP server, CLI commands, sidebar tab, and Claude Code skills.

**Architecture:** RAGFlow runs as a Docker Compose sidecar. A Python MCP server wraps its REST API with project lifecycle, auto-ingestion, and bibliography generation. `bin/vamp` manages Docker and project state via `vamp rag` subcommands. The sidebar's files tab is replaced with a RAG tab reading `.vamp/rag.json`.

**Tech Stack:** RAGFlow (Docker), Python 3.10+ (MCP server), Rust/Ratatui (sidebar), Bash (CLI), serde_json (state)

**Spec:** `docs/plans/2026-03-20-ragflow-sidecar-design.md`

---

## Pre-Implementation Notes (Read First)

These corrections override conflicting details in the tasks below. They were identified during plan review.

### API Verification Required
Before implementing the RAGFlow client (Task 2), **verify all API endpoints** against RAGFlow's actual documentation at https://ragflow.io/docs/http_api_reference. The endpoints in this plan are best-guess based on research — several are likely wrong:
- Retrieval may be at `/api/v1/retrieval` (global), not per-dataset
- Document deletion may use batch POST, not per-document DELETE
- Chunk retrieval endpoint may not exist as written
- Adjust all tests and client code to match the real API

### Command Struct (Not Enum)
The sidebar's `Command` in `sidebar/src/commands.rs` is a **flat struct** with `action: String`, not a Rust enum. Task 7 Steps 4-5 incorrectly describe adding enum variants. Instead, add constructor methods:
```rust
pub fn rag_init() -> Self {
    Self { action: "rag_init".to_string(), id: None, agent_type: None, name: None }
}
pub fn rag_resume() -> Self {
    Self { action: "rag_resume".to_string(), id: None, agent_type: None, name: None }
}
pub fn rag_suspend() -> Self {
    Self { action: "rag_suspend".to_string(), id: None, agent_type: None, name: None }
}
```
And call them as: `send_cmd(&app, commands::Command::rag_init())`

### MCP SDK Version
Pin `mcp>=1.0.0,<2.0.0` in pyproject.toml. Verify the exact entry point pattern against the installed version's docs. The `__main__.py` in Task 5 is a sketch — the real MCP SDK may use `server.run_stdio()` or a different async pattern.

### Install Script Variable
Task 9 references `$INSTALL_DIR` — the actual variable in `install.sh` is `$LIB_DIR` (line 62). Use `$LIB_DIR` when adding RAG file copying.

### Session-to-Project Binding
`update_rag_data()` in the watcher (Task 8) needs to know which RAG project is active. Use a marker file: `rag_init` and `rag_resume` write `.vamp/rag-active` containing `{"name": "project-name", "dataset_id": "ds-123"}`. `rag_suspend` deletes this file. The watcher reads `.vamp/rag-active` to determine the active project.

### Sidebar Cleanup When Removing Files Tab
Task 6-7 must also update these references to the old Files tab:
- `max_selectable_index()` in `app.rs` — change `Tab::Files` arm to `Tab::Rag`
- Footer rendering in `ui.rs` that calls `tabs::files::count_entries()` — replace with RAG project summary or remove
- `demo_state()` in `state.rs` — replace `TreeState` fixture with `RagState` fixture
- `visible_file_count()` in `app.rs` — remove or replace with RAG equivalent

### Tasks 6 and 7 Must Be One Commit
Task 6 alone produces code that doesn't compile (missing `tabs::rag` module). Merge Tasks 6 and 7 into a single implementation unit. Do all the changes together and commit once when `cargo build` passes.

### Missing Spec Tools
The plan is missing these tools from the spec. Add them during implementation:
- `rag_ingest_text` — client method + server handler for ingesting raw text with source label
- `rag_update_metadata` — client method + server handler for correcting document metadata
- `rag_citation` — server handler for getting a formatted citation for a single document
- `rag_query_document` — client method + server handler for querying within a specific document

### Missing Keybinding: 'd' for Delete Document
The spec defines `d` on the RAG tab for "Delete selected document (requires confirmation)". This requires:
- Selection state for documents in the RAG tab (use `app.selected_index`)
- A confirmation dialog (`Dialog::ConfirmDeleteDoc { doc_name }`)
- A command to send to the watcher

### CLI Function Implementations
Task 8 Step 3 only provides code for `rag_up`, `rag_list`, `rag_status`, and a description of `rag_setup`. The implementing agent must also write:
- `rag_init` — create dataset via curl, write to `projects.json` and `.vamp/rag-active`
- `rag_resume` — look up dataset by name, write `.vamp/rag-active`
- `rag_suspend` — remove `.vamp/rag-active`, update `projects.json`
- `rag_freeze` — export dataset, write to `~/.config/vamp/ragflow/frozen/{name}/`, delete from RAGFlow
- `rag_thaw` — re-import from frozen directory, activate by default
- `rag_close` — invoke bibliography generation (call MCP or Python script), update `projects.json`
- `rag_delete` — check lockfiles, delete dataset, remove from `projects.json`
- `rag_nuke` — require `--confirm` flag, `docker compose down -v`

---

## File Map

### New Files

| File | Responsibility |
|---|---|
| `rag/docker-compose.yml` | RAGFlow Docker Compose template (copied to ~/.config/vamp/ragflow/ on setup) |
| `rag/mcp/pyproject.toml` | Python package definition for vamp-rag MCP server |
| `rag/mcp/src/vamp_rag_mcp/__init__.py` | Package init |
| `rag/mcp/src/vamp_rag_mcp/__main__.py` | MCP entry point (stdio transport) |
| `rag/mcp/src/vamp_rag_mcp/server.py` | MCP tool definitions (all rag_* tools) |
| `rag/mcp/src/vamp_rag_mcp/ragflow_client.py` | RAGFlow REST API wrapper |
| `rag/mcp/src/vamp_rag_mcp/bibliography.py` | BibTeX + markdown bibliography generation |
| `rag/mcp/src/vamp_rag_mcp/state.py` | projects.json read/write, lockfile management |
| `rag/mcp/tests/test_ragflow_client.py` | Unit tests for RAGFlow client |
| `rag/mcp/tests/test_bibliography.py` | Unit tests for bibliography generation |
| `rag/mcp/tests/test_state.py` | Unit tests for project state management |
| `rag/mcp/tests/test_server.py` | Integration tests for MCP tools |
| `sidebar/src/tabs/rag.rs` | RAG tab rendering (replaces files.rs) |
| `tests/unit/rag_test.bats` | Bash unit tests for vamp rag subcommands |

### Modified Files

| File | Change |
|---|---|
| `bin/vamp` | Add `vamp rag` subcommand tree + `update_rag_data()` in watcher |
| `sidebar/src/app.rs` | Replace `Tab::Files` with `Tab::Rag`, add `RagState` field |
| `sidebar/src/tabs/mod.rs` | Replace `pub mod files` with `pub mod rag` |
| `sidebar/src/state.rs` | Add `RagState`, `RagProject`, `RagDocument`, `RagQuery` structs |
| `sidebar/src/main.rs` | Replace files tab keybindings with RAG tab keybindings |
| `sidebar/src/ui.rs` | Update `render_content()` match arm from Files to Rag |

### Deleted Files

| File | Reason |
|---|---|
| `sidebar/src/tabs/files.rs` | Replaced by `sidebar/src/tabs/rag.rs` |

---

## Phase 1: RAGFlow Docker Setup

### Task 1: Docker Compose Template

**Files:**
- Create: `rag/docker-compose.yml`

- [ ] **Step 1: Create the rag/ directory**

```bash
mkdir -p rag
```

- [ ] **Step 2: Write docker-compose.yml**

Create `rag/docker-compose.yml` with RAGFlow services. Use the slim image to minimize disk usage. Pin to a stable version. Set resource limits appropriate for M4 Max (48GB RAM). Expose API on port 9380.

```yaml
version: '3.8'

services:
  ragflow:
    image: infiniflow/ragflow:v0.18.0-slim
    container_name: ragflow-server
    ports:
      - "9380:9380"
      - "443:443"
      - "80:80"
    volumes:
      - ragflow_data:/ragflow/data
      - ragflow_logs:/ragflow/logs
    environment:
      - MYSQL_PASSWORD=ragflow_vamp
      - MINIO_PASSWORD=ragflow_vamp
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 8G

  mysql:
    image: mysql:8.0
    container_name: ragflow-mysql
    environment:
      - MYSQL_ROOT_PASSWORD=ragflow_vamp
      - MYSQL_DATABASE=ragflow
    volumes:
      - ragflow_mysql:/var/lib/mysql
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1G

  minio:
    image: minio/minio:latest
    container_name: ragflow-minio
    environment:
      - MINIO_ROOT_USER=ragflow
      - MINIO_ROOT_PASSWORD=ragflow_vamp
    volumes:
      - ragflow_minio:/data
    command: server /data --console-address ":9001"
    restart: unless-stopped

  elasticsearch:
    image: elasticsearch:8.11.3
    container_name: ragflow-es
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false
      - ES_JAVA_OPTS=-Xms1g -Xmx1g
    volumes:
      - ragflow_es:/usr/share/elasticsearch/data
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 2G

volumes:
  ragflow_data:
  ragflow_logs:
  ragflow_mysql:
  ragflow_minio:
  ragflow_es:
```

Note: The exact compose file may need adjustment based on RAGFlow's official compose template. Before writing this file, check RAGFlow's GitHub repo for the latest recommended docker-compose.yml and adapt it. The above is a starting template — the key requirements are: slim image, resource limits, `restart: unless-stopped`, named volumes for persistence.

- [ ] **Step 3: Verify the template is valid YAML**

```bash
python3 -c "import yaml; yaml.safe_load(open('rag/docker-compose.yml'))" 2>/dev/null || python3 -c "import json, subprocess; subprocess.run(['docker', 'compose', '-f', 'rag/docker-compose.yml', 'config', '--quiet'])"
```

- [ ] **Step 4: Commit**

```bash
git add rag/docker-compose.yml
git commit -m "feat(rag): add RAGFlow docker-compose template"
```

---

## Phase 2: Python MCP Server — Foundation

### Task 2: Project Structure & RAGFlow Client

**Files:**
- Create: `rag/mcp/pyproject.toml`
- Create: `rag/mcp/src/vamp_rag_mcp/__init__.py`
- Create: `rag/mcp/src/vamp_rag_mcp/ragflow_client.py`
- Create: `rag/mcp/tests/test_ragflow_client.py`

- [ ] **Step 1: Create directory structure**

```bash
mkdir -p rag/mcp/src/vamp_rag_mcp rag/mcp/tests
```

- [ ] **Step 2: Write pyproject.toml**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "vamp-rag-mcp"
version = "0.1.0"
description = "MCP server for RAGFlow integration with vamp"
requires-python = ">=3.10"
dependencies = [
    "mcp>=1.0.0",
    "httpx>=0.27.0",
    "bibtexparser>=2.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "respx>=0.21",
]

[tool.hatch.build.targets.wheel]
packages = ["src/vamp_rag_mcp"]
```

- [ ] **Step 3: Write `__init__.py`**

```python
"""Vamp RAG MCP Server - RAGFlow integration for Claude Code."""
```

- [ ] **Step 4: Write the failing test for RAGFlow client**

Create `rag/mcp/tests/test_ragflow_client.py`:

```python
import pytest
import httpx
import respx
from vamp_rag_mcp.ragflow_client import RAGFlowClient


@pytest.fixture
def client():
    return RAGFlowClient(
        base_url="http://localhost:9380",
        api_key="test-key",
    )


class TestHealthCheck:
    @respx.mock
    def test_healthy_returns_true(self, client):
        respx.get("http://localhost:9380/api/v1/system/status").mock(
            return_value=httpx.Response(200, json={"code": 0})
        )
        assert client.is_healthy() is True

    @respx.mock
    def test_unreachable_returns_false(self, client):
        respx.get("http://localhost:9380/api/v1/system/status").mock(
            side_effect=httpx.ConnectError("refused")
        )
        assert client.is_healthy() is False


class TestDatasetCRUD:
    @respx.mock
    def test_create_dataset(self, client):
        respx.post("http://localhost:9380/api/v1/datasets").mock(
            return_value=httpx.Response(200, json={
                "code": 0,
                "data": {"id": "ds-123", "name": "vamp-test-123"}
            })
        )
        result = client.create_dataset("vamp-test-123")
        assert result["id"] == "ds-123"

    @respx.mock
    def test_list_datasets(self, client):
        respx.get("http://localhost:9380/api/v1/datasets").mock(
            return_value=httpx.Response(200, json={
                "code": 0,
                "data": [{"id": "ds-123", "name": "vamp-test"}]
            })
        )
        datasets = client.list_datasets()
        assert len(datasets) == 1

    @respx.mock
    def test_delete_dataset(self, client):
        respx.delete("http://localhost:9380/api/v1/datasets/ds-123").mock(
            return_value=httpx.Response(200, json={"code": 0})
        )
        client.delete_dataset("ds-123")  # Should not raise


class TestDocumentIngestion:
    @respx.mock
    def test_upload_document(self, client, tmp_path):
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 fake content")
        respx.post("http://localhost:9380/api/v1/datasets/ds-123/documents").mock(
            return_value=httpx.Response(200, json={
                "code": 0,
                "data": [{"id": "doc-456", "name": "test.pdf", "status": "parsing"}]
            })
        )
        result = client.upload_document("ds-123", str(test_file))
        assert result[0]["id"] == "doc-456"

    @respx.mock
    def test_list_documents(self, client):
        respx.get("http://localhost:9380/api/v1/datasets/ds-123/documents").mock(
            return_value=httpx.Response(200, json={
                "code": 0,
                "data": {
                    "docs": [
                        {"id": "doc-456", "name": "test.pdf", "status": "COMPLETED", "chunk_count": 42}
                    ]
                }
            })
        )
        docs = client.list_documents("ds-123")
        assert docs[0]["chunk_count"] == 42

    @respx.mock
    def test_delete_document(self, client):
        respx.delete("http://localhost:9380/api/v1/datasets/ds-123/documents/doc-456").mock(
            return_value=httpx.Response(200, json={"code": 0})
        )
        client.delete_document("ds-123", "doc-456")  # Should not raise


class TestRetrieval:
    @respx.mock
    def test_query_returns_chunks(self, client):
        respx.post("http://localhost:9380/api/v1/datasets/ds-123/retrieval").mock(
            return_value=httpx.Response(200, json={
                "code": 0,
                "data": {
                    "chunks": [
                        {
                            "id": "chunk-1",
                            "content": "The protein folding rate...",
                            "document_id": "doc-456",
                            "document_name": "smith2025.pdf",
                            "similarity": 0.94,
                        }
                    ]
                }
            })
        )
        result = client.query("ds-123", "protein folding rates")
        assert len(result["chunks"]) == 1
        assert result["chunks"][0]["similarity"] == 0.94
```

- [ ] **Step 5: Run tests to verify they fail**

```bash
cd rag/mcp && python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]" && pytest tests/test_ragflow_client.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'vamp_rag_mcp.ragflow_client'`

- [ ] **Step 6: Implement RAGFlowClient**

Create `rag/mcp/src/vamp_rag_mcp/ragflow_client.py`:

```python
"""Wrapper around RAGFlow's REST API."""

from __future__ import annotations

import httpx
from pathlib import Path


class RAGFlowError(Exception):
    """Raised when RAGFlow API returns an error."""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"RAGFlow error {code}: {message}")


class RAGFlowClient:
    """Synchronous client for RAGFlow's REST API."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )

    def _request(self, method: str, path: str, **kwargs) -> dict:
        """Make a request and handle RAGFlow's response envelope."""
        resp = self._client.request(method, path, **kwargs)
        resp.raise_for_status()
        body = resp.json()
        if body.get("code", 0) != 0:
            raise RAGFlowError(body["code"], body.get("message", "Unknown error"))
        return body.get("data", {})

    # --- Health ---

    def is_healthy(self) -> bool:
        try:
            self._client.get("/api/v1/system/status")
            return True
        except (httpx.ConnectError, httpx.TimeoutException):
            return False

    # --- Datasets ---

    def create_dataset(self, name: str) -> dict:
        return self._request("POST", "/api/v1/datasets", json={"name": name})

    def list_datasets(self) -> list[dict]:
        return self._request("GET", "/api/v1/datasets")

    def delete_dataset(self, dataset_id: str) -> None:
        self._request("DELETE", f"/api/v1/datasets/{dataset_id}")

    def get_dataset(self, dataset_id: str) -> dict:
        return self._request("GET", f"/api/v1/datasets/{dataset_id}")

    # --- Documents ---

    def upload_document(self, dataset_id: str, file_path: str) -> list[dict]:
        path = Path(file_path)
        with open(path, "rb") as f:
            return self._request(
                "POST",
                f"/api/v1/datasets/{dataset_id}/documents",
                files={"file": (path.name, f)},
            )

    def list_documents(self, dataset_id: str) -> list[dict]:
        data = self._request("GET", f"/api/v1/datasets/{dataset_id}/documents")
        return data.get("docs", [])

    def delete_document(self, dataset_id: str, document_id: str) -> None:
        self._request("DELETE", f"/api/v1/datasets/{dataset_id}/documents/{document_id}")

    def get_document(self, dataset_id: str, document_id: str) -> dict:
        return self._request("GET", f"/api/v1/datasets/{dataset_id}/documents/{document_id}")

    # --- Retrieval ---

    def query(self, dataset_id: str, question: str, top_k: int = 5) -> dict:
        return self._request(
            "POST",
            f"/api/v1/datasets/{dataset_id}/retrieval",
            json={"question": question, "top_k": top_k},
        )

    def get_chunk(self, dataset_id: str, chunk_id: str) -> dict:
        return self._request("GET", f"/api/v1/datasets/{dataset_id}/chunks/{chunk_id}")
```

Note: The exact API paths and request/response shapes must be verified against RAGFlow's current API documentation before implementation. The above follows their documented v1 API patterns but endpoints may differ (e.g., retrieval might be at `/api/v1/retrieval` not per-dataset). Check https://ragflow.io/docs/http_api_reference and adjust accordingly.

- [ ] **Step 7: Run tests to verify they pass**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_ragflow_client.py -v
```

Expected: All PASS

- [ ] **Step 8: Commit**

```bash
git add rag/mcp/
git commit -m "feat(rag): add RAGFlow REST API client with tests"
```

---

### Task 3: Project State Management

**Files:**
- Create: `rag/mcp/src/vamp_rag_mcp/state.py`
- Create: `rag/mcp/tests/test_state.py`

- [ ] **Step 1: Write the failing test**

Create `rag/mcp/tests/test_state.py`:

```python
import json
import os
import pytest
from pathlib import Path
from vamp_rag_mcp.state import ProjectRegistry, ProjectState


@pytest.fixture
def registry(tmp_path):
    config_dir = tmp_path / "ragflow"
    config_dir.mkdir()
    return ProjectRegistry(config_dir=str(config_dir))


class TestProjectRegistry:
    def test_empty_registry(self, registry):
        assert registry.list_projects() == []

    def test_add_project(self, registry):
        registry.add_project("test-project", "ds-123")
        projects = registry.list_projects()
        assert len(projects) == 1
        assert projects[0]["name"] == "test-project"
        assert projects[0]["dataset_id"] == "ds-123"
        assert projects[0]["status"] == "active"

    def test_update_status(self, registry):
        registry.add_project("test-project", "ds-123")
        registry.update_status("test-project", "suspended")
        project = registry.get_project("test-project")
        assert project["status"] == "suspended"

    def test_remove_project(self, registry):
        registry.add_project("test-project", "ds-123")
        registry.remove_project("test-project")
        assert registry.list_projects() == []

    def test_persistence_across_instances(self, tmp_path):
        config_dir = tmp_path / "ragflow"
        config_dir.mkdir()
        r1 = ProjectRegistry(config_dir=str(config_dir))
        r1.add_project("test-project", "ds-123")
        r2 = ProjectRegistry(config_dir=str(config_dir))
        assert len(r2.list_projects()) == 1

    def test_name_validation_rejects_path_traversal(self, registry):
        with pytest.raises(ValueError, match="Invalid project name"):
            registry.add_project("../../etc/passwd", "ds-123")

    def test_name_validation_rejects_spaces(self, registry):
        with pytest.raises(ValueError, match="Invalid project name"):
            registry.add_project("my project", "ds-123")

    def test_name_validation_accepts_hyphens_underscores(self, registry):
        registry.add_project("my-project_v2", "ds-123")
        assert registry.get_project("my-project_v2") is not None

    def test_schema_version_is_set(self, registry):
        registry.add_project("test", "ds-123")
        raw = json.loads((Path(registry.config_dir) / "projects.json").read_text())
        assert raw["schema_version"] == 1


class TestLockfile:
    def test_acquire_lock(self, registry):
        registry.add_project("test-project", "ds-123")
        registry.acquire_lock("ds-123", "/path/to/project")
        assert registry.is_locked("ds-123")

    def test_release_lock(self, registry):
        registry.add_project("test-project", "ds-123")
        registry.acquire_lock("ds-123", "/path/to/project")
        registry.release_lock("ds-123")
        assert not registry.is_locked("ds-123")

    def test_stale_lock_cleanup(self, registry):
        registry.add_project("test-project", "ds-123")
        # Write a lockfile with a non-existent PID
        locks_dir = Path(registry.config_dir) / "locks"
        locks_dir.mkdir(exist_ok=True)
        lock_file = locks_dir / "ds-123.lock"
        lock_file.write_text(json.dumps({"pid": 999999999, "project_path": "/fake"}))
        assert not registry.is_locked("ds-123")  # Stale lock should be cleaned up


class TestRagJsonWriter:
    def test_write_rag_json(self, registry, tmp_path):
        project_dir = tmp_path / "myproject"
        vamp_dir = project_dir / ".vamp"
        vamp_dir.mkdir(parents=True)
        registry.add_project("test-project", "ds-123")
        registry.write_rag_json(
            str(vamp_dir / "rag.json"),
            active_project="test-project",
            documents=[],
            recent_queries=[],
            ragflow_healthy=True,
        )
        data = json.loads((vamp_dir / "rag.json").read_text())
        assert data["schema_version"] == 1
        assert data["active_project"]["name"] == "test-project"
        assert data["ragflow_healthy"] is True
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_state.py -v
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement ProjectRegistry**

Create `rag/mcp/src/vamp_rag_mcp/state.py`:

```python
"""Project registry and state management for vamp-rag."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Project name: alphanumeric, hyphens, underscores. Max 64 chars.
_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

ProjectState = str  # "active" | "suspended" | "frozen" | "archived"


class ProjectRegistry:
    """Manages the global project registry at ~/.config/vamp/ragflow/projects.json."""

    def __init__(self, config_dir: str):
        self.config_dir = config_dir
        self._registry_path = Path(config_dir) / "projects.json"
        self._locks_dir = Path(config_dir) / "locks"

    def _read(self) -> dict:
        if not self._registry_path.exists():
            return {"schema_version": 1, "projects": []}
        return json.loads(self._registry_path.read_text())

    def _write(self, data: dict) -> None:
        data["schema_version"] = 1
        tmp = self._registry_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.rename(self._registry_path)

    @staticmethod
    def _validate_name(name: str) -> None:
        if not _NAME_RE.match(name):
            raise ValueError(
                f"Invalid project name: '{name}'. "
                "Must be 1-64 chars, alphanumeric/hyphens/underscores, "
                "starting with alphanumeric."
            )

    def list_projects(self) -> list[dict]:
        return self._read()["projects"]

    def get_project(self, name: str) -> dict | None:
        for p in self._read()["projects"]:
            if p["name"] == name:
                return p
        return None

    def add_project(self, name: str, dataset_id: str) -> dict:
        self._validate_name(name)
        data = self._read()
        now = datetime.now(timezone.utc).isoformat()
        project = {
            "name": name,
            "dataset_id": dataset_id,
            "created_at": now,
            "last_active": now,
            "status": "active",
            "doc_count": 0,
            "size_mb": 0,
        }
        # Remove existing with same name
        data["projects"] = [p for p in data["projects"] if p["name"] != name]
        data["projects"].append(project)
        self._write(data)
        return project

    def update_status(self, name: str, status: ProjectState) -> None:
        data = self._read()
        for p in data["projects"]:
            if p["name"] == name:
                p["status"] = status
                p["last_active"] = datetime.now(timezone.utc).isoformat()
                break
        self._write(data)

    def update_project(self, name: str, **kwargs) -> None:
        data = self._read()
        for p in data["projects"]:
            if p["name"] == name:
                p.update(kwargs)
                p["last_active"] = datetime.now(timezone.utc).isoformat()
                break
        self._write(data)

    def remove_project(self, name: str) -> None:
        data = self._read()
        data["projects"] = [p for p in data["projects"] if p["name"] != name]
        self._write(data)

    # --- Lockfiles ---

    def acquire_lock(self, dataset_id: str, project_path: str) -> None:
        self._locks_dir.mkdir(parents=True, exist_ok=True)
        lock_file = self._locks_dir / f"{dataset_id}.lock"
        lock_file.write_text(json.dumps({
            "pid": os.getpid(),
            "project_path": project_path,
        }))

    def release_lock(self, dataset_id: str) -> None:
        lock_file = self._locks_dir / f"{dataset_id}.lock"
        if lock_file.exists():
            lock_file.unlink()

    def is_locked(self, dataset_id: str) -> bool:
        lock_file = self._locks_dir / f"{dataset_id}.lock"
        if not lock_file.exists():
            return False
        try:
            lock_data = json.loads(lock_file.read_text())
            pid = lock_data["pid"]
            # Check if process is still running
            os.kill(pid, 0)
            return True
        except (ProcessLookupError, PermissionError, json.JSONDecodeError, KeyError):
            # Stale lock — clean up
            lock_file.unlink(missing_ok=True)
            return False

    # --- rag.json writer ---

    def write_rag_json(
        self,
        output_path: str,
        active_project: str | None,
        documents: list[dict],
        recent_queries: list[dict],
        ragflow_healthy: bool,
    ) -> None:
        active = None
        if active_project:
            proj = self.get_project(active_project)
            if proj:
                active = {
                    **proj,
                    "documents": documents,
                    "recent_queries": recent_queries,
                }

        data = {
            "schema_version": 1,
            "active_project": active,
            "projects": self.list_projects(),
            "ragflow_healthy": ragflow_healthy,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        out = Path(output_path)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.rename(out)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_state.py -v
```

Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add rag/mcp/src/vamp_rag_mcp/state.py rag/mcp/tests/test_state.py
git commit -m "feat(rag): add project registry and state management"
```

---

### Task 4: Bibliography Generation

**Files:**
- Create: `rag/mcp/src/vamp_rag_mcp/bibliography.py`
- Create: `rag/mcp/tests/test_bibliography.py`

- [ ] **Step 1: Write the failing test**

Create `rag/mcp/tests/test_bibliography.py`:

```python
import pytest
from vamp_rag_mcp.bibliography import generate_bibtex, generate_markdown, extract_bibtex_key


class TestBibtexKeyGeneration:
    def test_basic_key(self):
        assert extract_bibtex_key("Smith", 2025, "Protein Folding") == "smith2025protein"

    def test_no_author(self):
        key = extract_bibtex_key("", 2025, "Protein Folding")
        assert key == "unknown2025protein"

    def test_special_chars_stripped(self):
        key = extract_bibtex_key("O'Brien", 2025, "A Test: Paper!")
        assert key == "obrien2025a"


class TestBibtexGeneration:
    def test_single_document(self):
        docs = [{
            "name": "smith2025-protein.pdf",
            "metadata": {
                "title": "Protein Folding Dynamics",
                "authors": "Smith, J. and Chen, L.",
                "year": "2025",
                "doi": "10.1038/example",
                "journal": "Nature",
            },
            "chunks": 156,
            "query_count": 12,
            "ingested_at": "2026-03-20",
        }]
        bib = generate_bibtex(docs)
        assert "@article{" in bib
        assert "Protein Folding Dynamics" in bib
        assert "10.1038/example" in bib

    def test_missing_metadata_fields(self):
        docs = [{
            "name": "unknown-paper.pdf",
            "metadata": {},
            "chunks": 10,
            "query_count": 0,
            "ingested_at": "2026-03-20",
        }]
        bib = generate_bibtex(docs)
        assert "@misc{" in bib  # Falls back to misc type
        assert "unknown-paper.pdf" in bib


class TestMarkdownGeneration:
    def test_includes_project_header(self):
        md = generate_markdown(
            project_name="protein-folding",
            start_date="2026-03-20",
            end_date="2026-04-15",
            documents=[],
            queries=[],
        )
        assert "# Research Bibliography: protein-folding" in md
        assert "2026-03-20" in md

    def test_includes_document_entries(self):
        docs = [{
            "name": "smith2025.pdf",
            "metadata": {"title": "Protein Folding", "authors": "Smith, J."},
            "pages": 24,
            "chunks": 156,
            "query_count": 12,
            "top_sections": [("Results", 8), ("Discussion", 3)],
            "top_passages": [
                {"text": "The folding rate was measured at 3.2", "page": 12}
            ],
        }]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", docs, [])
        assert "Smith, J." in md
        assert "156 chunks" in md
        assert "Queried:** 12" in md

    def test_includes_query_log(self):
        queries = [
            {"query": "folding rates", "count": 15, "avg_results": 4.2},
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", [], queries)
        assert "folding rates" in md
        assert "15" in md
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_bibliography.py -v
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement bibliography generation**

Create `rag/mcp/src/vamp_rag_mcp/bibliography.py`:

```python
"""Generate BibTeX and annotated markdown bibliographies."""

from __future__ import annotations

import re


def extract_bibtex_key(author: str, year: int | str, title: str) -> str:
    """Generate a BibTeX citation key from metadata."""
    surname = (author.split(",")[0].split(" ")[0] if author else "unknown").lower()
    surname = re.sub(r"[^a-z]", "", surname)
    first_word = re.sub(r"[^a-z]", "", (title.split()[0] if title else "untitled").lower())
    return f"{surname}{year}{first_word}"


def generate_bibtex(documents: list[dict]) -> str:
    """Generate a BibTeX file from document metadata."""
    entries = []
    for doc in documents:
        meta = doc.get("metadata", {})
        title = meta.get("title", doc["name"])
        authors = meta.get("authors", "")
        year = meta.get("year", "")
        doi = meta.get("doi", "")
        journal = meta.get("journal", "")

        key = extract_bibtex_key(authors, year, title)
        entry_type = "article" if journal else "misc"

        chunks = doc.get("chunks", 0)
        query_count = doc.get("query_count", 0)
        ingested = doc.get("ingested_at", "")

        lines = [f"@{entry_type}{{{key},"]
        lines.append(f"  title     = {{{title}}},")
        if authors:
            lines.append(f"  author    = {{{authors}}},")
        if journal:
            lines.append(f"  journal   = {{{journal}}},")
        if year:
            lines.append(f"  year      = {{{year}}},")
        if doi:
            lines.append(f"  doi       = {{{doi}}},")
        lines.append(f"  note      = {{Ingested {ingested}. {chunks} chunks, queried {query_count} times.}},")
        lines.append("}")
        entries.append("\n".join(lines))

    return "\n\n".join(entries) + "\n"


def generate_markdown(
    project_name: str,
    start_date: str,
    end_date: str,
    documents: list[dict],
    queries: list[dict],
) -> str:
    """Generate an annotated markdown bibliography."""
    lines = [
        f"# Research Bibliography: {project_name}",
        "",
        f"Project active: {start_date} → {end_date}",
        f"Documents ingested: {len(documents)}",
        f"Total queries: {sum(q.get('count', 0) for q in queries)}",
        "",
        "## Sources",
        "",
    ]

    for doc in documents:
        meta = doc.get("metadata", {})
        title = meta.get("title", doc.get("name", "Untitled"))
        authors = meta.get("authors", "Unknown")
        name = doc.get("name", "")
        pages = doc.get("pages", "?")
        chunks = doc.get("chunks", 0)
        query_count = doc.get("query_count", 0)

        lines.append(f"### {authors} — {title}")
        lines.append(f"- **File:** {name} ({pages} pages, {chunks} chunks)")
        lines.append(f"- **Queried:** {query_count} times")

        top_sections = doc.get("top_sections", [])
        if top_sections:
            sections_str = ", ".join(f"{s} ({c}×)" for s, c in top_sections)
            lines.append(f"- **Top retrieved sections:** {sections_str}")

        top_passages = doc.get("top_passages", [])
        for passage in top_passages:
            text = passage.get("text", "")
            page = passage.get("page", "?")
            lines.append(f'  > "{text}" (p. {page})')

        lines.append("")

    if queries:
        lines.extend([
            "## Query Log Summary",
            "| Query | Count | Avg Results |",
            "|-------|-------|-------------|",
        ])
        for q in queries:
            lines.append(f"| \"{q['query']}\" | {q.get('count', 0)} | {q.get('avg_results', 0)} |")
        lines.append("")

    return "\n".join(lines)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_bibliography.py -v
```

Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add rag/mcp/src/vamp_rag_mcp/bibliography.py rag/mcp/tests/test_bibliography.py
git commit -m "feat(rag): add bibliography generation (BibTeX + markdown)"
```

---

### Task 5: MCP Server

**Files:**
- Create: `rag/mcp/src/vamp_rag_mcp/__main__.py`
- Create: `rag/mcp/src/vamp_rag_mcp/server.py`
- Create: `rag/mcp/tests/test_server.py`

- [ ] **Step 1: Write the failing test**

Create `rag/mcp/tests/test_server.py`:

```python
import pytest
from unittest.mock import MagicMock, patch
from vamp_rag_mcp.server import VampRagServer


@pytest.fixture
def mock_ragflow():
    client = MagicMock()
    client.is_healthy.return_value = True
    client.list_datasets.return_value = []
    return client


@pytest.fixture
def server(mock_ragflow, tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    return VampRagServer(
        ragflow_client=mock_ragflow,
        config_dir=str(config_dir),
    )


class TestStatus:
    def test_status_no_active_project(self, server):
        result = server.handle_rag_status()
        assert result["active_project"] is None
        assert result["ragflow_healthy"] is True

    def test_status_ragflow_down(self, server, mock_ragflow):
        mock_ragflow.is_healthy.return_value = False
        result = server.handle_rag_status()
        assert result["ragflow_healthy"] is False
        assert "not running" in result["error"]


class TestProjectLifecycle:
    def test_init_creates_project(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        result = server.handle_rag_init_project(name="test")
        assert result["name"] == "test"
        assert result["dataset_id"] == "ds-123"

    def test_init_fails_without_ragflow(self, server, mock_ragflow):
        mock_ragflow.is_healthy.return_value = False
        result = server.handle_rag_init_project(name="test")
        assert "error" in result

    def test_suspend_clears_active(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        server.handle_rag_init_project(name="test")
        result = server.handle_rag_suspend_project()
        assert result["status"] == "suspended"
        status = server.handle_rag_status()
        assert status["active_project"] is None

    def test_list_projects(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        server.handle_rag_init_project(name="test")
        result = server.handle_rag_list_projects()
        assert len(result["projects"]) == 1


class TestIngestion:
    def test_ingest_requires_active_project(self, server):
        result = server.handle_rag_ingest(file_path="/tmp/test.pdf")
        assert "error" in result
        assert "no active project" in result["error"].lower()

    def test_ingest_uploads_document(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        server.handle_rag_init_project(name="test")
        mock_ragflow.upload_document.return_value = [{"id": "doc-1", "name": "test.pdf", "status": "parsing"}]
        result = server.handle_rag_ingest(file_path="/tmp/test.pdf")
        assert result["documents"][0]["id"] == "doc-1"


class TestRetrieval:
    def test_query_requires_active_project(self, server):
        result = server.handle_rag_query(question="test")
        assert "error" in result

    def test_query_returns_chunks(self, server, mock_ragflow):
        mock_ragflow.create_dataset.return_value = {"id": "ds-123", "name": "vamp-test"}
        server.handle_rag_init_project(name="test")
        mock_ragflow.query.return_value = {
            "chunks": [{"content": "test content", "similarity": 0.9}]
        }
        result = server.handle_rag_query(question="test query")
        assert len(result["chunks"]) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/test_server.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement VampRagServer**

Create `rag/mcp/src/vamp_rag_mcp/server.py`. This is the core server class containing handler methods for each MCP tool. Each handler method validates preconditions (active project exists, RAGFlow is healthy), calls the RAGFlow client, updates state, and returns structured results.

Key patterns:
- All handlers return `dict` (serialized to JSON by MCP framework)
- Error responses use `{"error": "description"}` format
- Active project tracked via `self._active_project: str | None`
- State changes written to `ProjectRegistry` immediately
- Query results formatted with citation metadata per the spec

- [ ] **Step 4: Implement `__main__.py`**

Create `rag/mcp/src/vamp_rag_mcp/__main__.py`:

```python
"""Entry point for vamp-rag MCP server."""

import os
import sys
from pathlib import Path

from mcp.server import Server
from mcp.server.stdio import stdio_server

from .ragflow_client import RAGFlowClient
from .server import VampRagServer


def main():
    config_dir = os.environ.get("VAMP_RAG_CONFIG", os.path.expanduser("~/.config/vamp/ragflow"))
    api_url = os.environ.get("RAGFLOW_API_URL", "http://localhost:9380")

    # Read API key from .env file
    env_file = Path(config_dir) / ".env"
    api_key = ""
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("RAGFLOW_API_KEY="):
                api_key = line.split("=", 1)[1].strip()
                break

    ragflow = RAGFlowClient(base_url=api_url, api_key=api_key)
    vamp_server = VampRagServer(ragflow_client=ragflow, config_dir=config_dir)

    app = Server("vamp-rag")

    # Register all MCP tools — each tool calls the corresponding
    # vamp_server.handle_rag_*() method.
    # Use @app.tool() decorator for each tool.
    # See MCP Python SDK docs for exact decorator syntax.
    vamp_server.register_tools(app)

    import asyncio
    asyncio.run(stdio_server(app))


if __name__ == "__main__":
    main()
```

Note: The exact MCP SDK registration syntax should be verified against the current `mcp` package documentation. The pattern is typically `@app.tool("tool_name")` decorators or `app.add_tool()` calls.

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/ -v
```

Expected: All PASS

- [ ] **Step 6: Commit**

```bash
git add rag/mcp/src/vamp_rag_mcp/__main__.py rag/mcp/src/vamp_rag_mcp/server.py rag/mcp/tests/test_server.py
git commit -m "feat(rag): add MCP server with tool handlers"
```

---

## Phase 3: Sidebar RAG Tab

### Task 6: State Structs

**Files:**
- Modify: `sidebar/src/state.rs` — add RAG state structs
- Modify: `sidebar/src/app.rs` — add RagState field, replace Tab::Files with Tab::Rag

- [ ] **Step 1: Add RAG state structs to state.rs**

Add to `sidebar/src/state.rs` (after existing struct definitions):

```rust
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RagState {
    #[serde(default)]
    pub schema_version: u32,
    #[serde(default)]
    pub active_project: Option<RagActiveProject>,
    #[serde(default)]
    pub projects: Vec<RagProject>,
    #[serde(default)]
    pub ragflow_healthy: bool,
    #[serde(default)]
    pub updated_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RagActiveProject {
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub dataset_id: String,
    #[serde(default)]
    pub status: String,
    #[serde(default)]
    pub doc_count: u32,
    #[serde(default)]
    pub size_mb: u32,
    #[serde(default)]
    pub documents: Vec<RagDocument>,
    #[serde(default)]
    pub recent_queries: Vec<RagQuery>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RagProject {
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub status: String,
    #[serde(default)]
    pub doc_count: u32,
    #[serde(default)]
    pub size_mb: u32,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RagDocument {
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub status: String,
    #[serde(default)]
    pub pages: u32,
    #[serde(default)]
    pub chunks: u32,
    #[serde(default)]
    pub ingested_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RagQuery {
    #[serde(default)]
    pub query: String,
    #[serde(default)]
    pub results: u32,
    #[serde(default)]
    pub timestamp: String,
}
```

- [ ] **Step 2: Update Tab enum in app.rs**

In `sidebar/src/app.rs`, replace `Tab::Files` with `Tab::Rag` in:
- The `Tab` enum definition
- `Tab::ALL` array
- `Tab::label()` — return `"rag"` instead of `"files"`
- `Tab::short_label()` — return `"RAG"` instead of `"FIL"`
- `Tab::index()` and `Tab::from_index()` — same index (4, since 0-based)

- [ ] **Step 3: Add RagState to App struct**

In `sidebar/src/app.rs`:
- Add `pub rag_state: RagState` field to `App` struct (replace `tree_state: TreeState`)
- Add `pub rag_mtime: Option<SystemTime>` field (replace `tree_mtime`)
- Remove `pub collapsed_dirs: HashSet<String>` field (files-tab only)
- In `reload_aux_data()`: replace the `tree.json` loading block with `rag.json` loading:

```rust
// rag.json - RAG state
let rag_path = vamp_dir.join("rag.json");
if let Some(new_mtime) = check_mtime(&rag_path, &self.rag_mtime) {
    self.rag_mtime = Some(new_mtime);
    if let Ok(contents) = std::fs::read_to_string(&rag_path) {
        if let Ok(state) = serde_json::from_str(&contents) {
            self.rag_state = state;
        }
    }
}
```

- [ ] **Step 4: Verify it compiles (with placeholder tab)**

```bash
cd sidebar && cargo check
```

Expected: Compile errors for missing `tabs::rag` module and `files` references. That's expected — we'll fix in the next task.

- [ ] **Step 5: Commit**

```bash
git add sidebar/src/state.rs sidebar/src/app.rs
git commit -m "feat(rag): add RAG state structs, replace Tab::Files with Tab::Rag"
```

---

### Task 7: RAG Tab Rendering

**Files:**
- Delete: `sidebar/src/tabs/files.rs`
- Create: `sidebar/src/tabs/rag.rs`
- Modify: `sidebar/src/tabs/mod.rs`
- Modify: `sidebar/src/ui.rs`
- Modify: `sidebar/src/main.rs`

- [ ] **Step 1: Delete files.rs and update mod.rs**

Delete `sidebar/src/tabs/files.rs`.

In `sidebar/src/tabs/mod.rs`, replace `pub mod files;` with `pub mod rag;`.

- [ ] **Step 2: Create rag.rs**

Create `sidebar/src/tabs/rag.rs`. Follow the metrics.rs pattern (builds `Vec<Line>`, renders as `Paragraph`):

```rust
use ratatui::prelude::*;
use ratatui::widgets::{Block, Borders, List, ListItem, Paragraph};
use crate::app::App;
use crate::theme;

/// Status icon and color for project states.
fn project_status_icon(status: &str) -> (&'static str, Color) {
    match status {
        "active"    => ("●", theme::GREEN),
        "suspended" => ("◆", theme::YELLOW),
        "frozen"    => ("❄", theme::BLUE),
        "archived"  => ("▪", theme::DIM),
        _           => ("?", theme::DIM),
    }
}

/// Document parsing status icon.
fn doc_status_icon(status: &str) -> (&'static str, Color) {
    match status {
        "parsed" | "COMPLETED" => ("●", theme::GREEN),
        "parsing"              => ("◐", theme::YELLOW),
        "failed"               => ("✗", theme::RED),
        _                      => ("○", theme::DIM),
    }
}

pub fn render(frame: &mut Frame, area: Rect, app: &App) {
    let rag = &app.rag_state;
    let mut lines: Vec<Line> = Vec::new();

    // Active project section
    match &rag.active_project {
        Some(project) => {
            // Project name (highlighted)
            lines.push(Line::from(vec![
                Span::styled("  ▸ ", Style::default().fg(theme::ACCENT)),
                Span::styled(&project.name, Style::default().fg(theme::BRIGHT).add_modifier(Modifier::BOLD)),
            ]));
            // Status line
            let (icon, color) = project_status_icon(&project.status);
            lines.push(Line::from(vec![
                Span::styled("    Status: ", Style::default().fg(theme::DIM)),
                Span::styled(format!("{} {}", icon, project.status), Style::default().fg(color)),
            ]));
            // Doc count + size
            lines.push(Line::from(vec![
                Span::styled(
                    format!("    Docs: {}  Size: {}M", project.doc_count, project.size_mb),
                    Style::default().fg(theme::FG),
                ),
            ]));
            // Health indicator
            if !rag.ragflow_healthy {
                lines.push(Line::from(""));
                lines.push(Line::from(Span::styled(
                    "    ⚠ RAGFlow: offline",
                    Style::default().fg(theme::RED).add_modifier(Modifier::BOLD),
                )));
            }
            lines.push(Line::from(""));

            // Documents section
            if !project.documents.is_empty() {
                lines.push(Line::from(Span::styled(
                    "  DOCUMENTS",
                    Style::default().fg(theme::ACCENT).add_modifier(Modifier::BOLD),
                )));
                for doc in &project.documents {
                    let (icon, color) = doc_status_icon(&doc.status);
                    lines.push(Line::from(vec![
                        Span::styled(format!("  {} ", icon), Style::default().fg(color)),
                        Span::styled(&doc.name, Style::default().fg(theme::FG)),
                    ]));
                }
                lines.push(Line::from(""));
            }

            // Recent queries section
            if !project.recent_queries.is_empty() {
                lines.push(Line::from(Span::styled(
                    "  RECENT QUERIES",
                    Style::default().fg(theme::SECONDARY).add_modifier(Modifier::BOLD),
                )));
                for q in project.recent_queries.iter().rev().take(5) {
                    let query_display = if q.query.len() > 20 {
                        format!("{}…", &q.query[..19])
                    } else {
                        q.query.clone()
                    };
                    lines.push(Line::from(vec![
                        Span::styled(
                            format!("  \"{}\"", query_display),
                            Style::default().fg(theme::FG),
                        ),
                        Span::styled(
                            format!(" {} ↩", q.results),
                            Style::default().fg(theme::DIM),
                        ),
                    ]));
                }
                lines.push(Line::from(""));
            }
        }
        None => {
            // No active project
            lines.push(Line::from(""));
            lines.push(Line::from(Span::styled(
                "  No active RAG project",
                Style::default().fg(theme::DIM),
            )));
            lines.push(Line::from(""));
            if !rag.ragflow_healthy {
                lines.push(Line::from(Span::styled(
                    "  RAGFlow: offline",
                    Style::default().fg(theme::RED),
                )));
                lines.push(Line::from(Span::styled(
                    "  Run `vamp rag up` to start",
                    Style::default().fg(theme::DIM),
                )));
            } else {
                lines.push(Line::from(Span::styled(
                    "  Press 'R' to init",
                    Style::default().fg(theme::DIM),
                )));
                lines.push(Line::from(Span::styled(
                    "  or `vamp rag init`",
                    Style::default().fg(theme::DIM),
                )));
            }
            lines.push(Line::from(""));
        }
    }

    // Projects section (always shown)
    if !rag.projects.is_empty() {
        lines.push(Line::from(Span::styled(
            "  PROJECTS",
            Style::default().fg(theme::PEACH).add_modifier(Modifier::BOLD),
        )));
        for proj in &rag.projects {
            let (icon, color) = project_status_icon(&proj.status);
            let is_active = rag.active_project.as_ref().map_or(false, |a| a.name == proj.name);
            let name_style = if is_active {
                Style::default().fg(theme::BRIGHT)
            } else {
                Style::default().fg(theme::FG)
            };
            let prefix = if is_active { "  ▸ " } else { "    " };
            lines.push(Line::from(vec![
                Span::styled(prefix, Style::default().fg(theme::DIM)),
                Span::styled(&proj.name, name_style),
                Span::styled(format!("  {}", icon), Style::default().fg(color)),
            ]));
        }
    }

    let content = Paragraph::new(lines)
        .block(Block::default().borders(Borders::NONE));
    frame.render_widget(content, area);
}
```

- [ ] **Step 3: Update ui.rs render dispatch**

In `sidebar/src/ui.rs`, in the `render_content()` function, change:
```rust
Tab::Files => tabs::files::render(frame, content_area, app),
```
to:
```rust
Tab::Rag => tabs::rag::render(frame, content_area, app),
```

- [ ] **Step 4: Update keybindings in main.rs**

In `sidebar/src/main.rs`, replace the files tab keybinding block (the `Tab::Files` match arm that handles `Enter` for collapse/expand) with RAG tab keybindings:

```rust
// RAG tab keybindings
if app.active_tab == Tab::Rag {
    match key.code {
        KeyCode::Char('R') => {
            // Init new RAG project — send command to watcher
            send_cmd(&app, commands::Command::RagInit);
        }
        KeyCode::Char('r') => {
            // Resume selected project — would need selection state
            // For now, send resume command
            send_cmd(&app, commands::Command::RagResume);
        }
        KeyCode::Char('s') => {
            send_cmd(&app, commands::Command::RagSuspend);
        }
        _ => {}
    }
}
```

Note: The `commands::Command` enum in `commands.rs` will also need new variants. Add `RagInit`, `RagResume`, `RagSuspend` variants and their JSON serialization.

- [ ] **Step 5: Update commands.rs**

Add RAG command variants to `sidebar/src/commands.rs`:

```rust
// Add to Command enum:
RagInit,
RagResume,
RagSuspend,

// Add to serialization:
Command::RagInit => json!({"action": "rag_init"}),
Command::RagResume => json!({"action": "rag_resume"}),
Command::RagSuspend => json!({"action": "rag_suspend"}),
```

- [ ] **Step 6: Remove collapsed_dirs references from main.rs**

Remove the `collapsed_dirs` toggle logic from main.rs that was in the Files tab keybinding section. Also remove any `use` imports for `HashSet` if no longer needed.

- [ ] **Step 7: Verify it compiles and builds**

```bash
cd sidebar && cargo build
```

Expected: Clean build with no errors.

- [ ] **Step 8: Commit**

```bash
git add sidebar/src/tabs/rag.rs sidebar/src/tabs/mod.rs sidebar/src/ui.rs sidebar/src/main.rs sidebar/src/commands.rs
git rm sidebar/src/tabs/files.rs
git commit -m "feat(rag): replace files tab with RAG tab in sidebar"
```

---

## Phase 4: CLI Commands

### Task 8: `vamp rag` Subcommand

**Files:**
- Modify: `bin/vamp` — add rag subcommand tree, rag helper functions, watcher update
- Create: `tests/unit/rag_test.bats`

- [ ] **Step 1: Add rag subcommand dispatch**

In `bin/vamp`, add a `rag)` case in the main subcommand parser (around line 2915, after `agent)`):

```bash
rag)
    shift
    handle_rag_subcommand "$@"
    ;;
```

- [ ] **Step 2: Add handle_rag_subcommand function**

Add near the agent handler functions:

```bash
handle_rag_subcommand() {
    case "${1:-}" in
        setup)    shift; rag_setup "$@" ;;
        init)     shift; rag_init "$@" ;;
        resume)   shift; rag_resume "$@" ;;
        suspend)  rag_suspend ;;
        freeze)   shift; rag_freeze "$@" ;;
        thaw)     shift; rag_thaw "$@" ;;
        close)    shift; rag_close "$@" ;;
        delete)   shift; rag_delete "$@" ;;
        list|ls)  rag_list ;;
        status)   rag_status ;;
        up)       rag_up ;;
        down)     rag_down ;;
        nuke)     shift; rag_nuke "$@" ;;
        help|*)   show_rag_help ;;
    esac
}
```

- [ ] **Step 3: Implement core rag functions**

Implement each function. Key implementations:

**rag_setup()** — One-time Docker setup:
1. Check Docker is installed and running
2. Create `~/.config/vamp/ragflow/` directory
3. Copy `docker-compose.yml` template from `~/.local/share/vamp/rag/`
4. Run `docker compose pull`
5. Run `docker compose up -d`
6. Wait for RAGFlow health (poll `/api/v1/system/status` up to 60s)
7. Generate API key via RAGFlow admin API
8. Write `.env` file with `chmod 600`
9. Install MCP venv: `python3 -m venv ~/.local/share/vamp/vamp-rag-mcp/.venv`
10. Install package: `pip install -e ~/.local/share/vamp/rag/mcp/`
11. Initialize `projects.json`
12. Print success message

**rag_init()** — Create new project:
1. Check RAGFlow is running (`rag_check_health`)
2. Validate project name (alphanumeric + hyphens + underscores)
3. Create dataset via RAGFlow API: `curl -X POST localhost:9380/api/v1/datasets`
4. Add to `projects.json`
5. Write `.vamp/rag.json`
6. Print success

**rag_up() / rag_down()** — Container management:
```bash
rag_up() {
    local compose_file="$HOME/.config/vamp/ragflow/docker-compose.yml"
    if [ ! -f "$compose_file" ]; then
        echo "RAGFlow not set up. Run: vamp rag setup"
        return 1
    fi
    docker compose -f "$compose_file" up -d
}
```

**rag_list()** — Read and display `projects.json`:
```bash
rag_list() {
    local registry="$HOME/.config/vamp/ragflow/projects.json"
    if [ ! -f "$registry" ]; then
        echo "No RAG projects. Run: vamp rag init <name>"
        return 0
    fi
    jq -r '.projects[] | "\(.status | if . == "active" then "●" elif . == "suspended" then "◆" elif . == "frozen" then "❄" else "▪" end)  \(.name)\t\(.doc_count) docs\t\(.size_mb)M"' "$registry" | column -t
}
```

**rag_status()** — Show current state:
```bash
rag_status() {
    local rag_json="$VAMP_DIR/rag.json"
    if [ -f "$rag_json" ]; then
        jq '.' "$rag_json"
    else
        echo "No active RAG session in this project."
        rag_list
    fi
}
```

- [ ] **Step 4: Add update_rag_data() to watcher**

In the command watcher loop, replace `update_tree_data` with `update_rag_data`:

```bash
update_rag_data() {
    local project_dir="$1"
    local rag_file="$project_dir/$VAMP_DIR/rag.json"
    local registry="$HOME/.config/vamp/ragflow/projects.json"
    local ragflow_url="http://localhost:9380"

    # Check RAGFlow health
    local healthy="false"
    if curl -sf "$ragflow_url/api/v1/system/status" >/dev/null 2>&1; then
        healthy="true"
    fi

    # Read projects from registry
    local projects="[]"
    if [ -f "$registry" ]; then
        projects=$(jq '.projects' "$registry" 2>/dev/null || echo "[]")
    fi

    # Check for active project in this session
    local active_project="null"
    # (Read from a session-specific marker file or rag.json itself)

    local now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    local rag_json
    rag_json=$(jq -n \
        --argjson schema 1 \
        --argjson active "$active_project" \
        --argjson projects "$projects" \
        --argjson healthy "$healthy" \
        --arg updated "$now" \
        '{
            schema_version: $schema,
            active_project: $active,
            projects: $projects,
            ragflow_healthy: $healthy,
            updated_at: $updated
        }')

    echo "$rag_json" > "$rag_file.tmp" && mv "$rag_file.tmp" "$rag_file"
}
```

In the watcher tick logic, replace the tree update line with:
```bash
# Every 5 seconds (staggered)
if (( tick % 5 == 3 )); then
    (update_rag_data "$project_dir") 2>/dev/null || true
fi
```

- [ ] **Step 5: Add rag command handling to watcher command processor**

In the command watcher's command processing case statement, add:

```bash
rag_init)
    # Prompt would come from sidebar — for now just log
    log_activity "$project_dir" "rag" "init_requested" "RAG init requested from sidebar"
    ;;
rag_resume)
    log_activity "$project_dir" "rag" "resume_requested" "RAG resume requested from sidebar"
    ;;
rag_suspend)
    rag_suspend
    log_activity "$project_dir" "rag" "suspended" "RAG project suspended"
    ;;
```

- [ ] **Step 6: Add show_rag_help()**

```bash
show_rag_help() {
    cat <<'EOF'
Usage: vamp rag <command>

Commands:
  setup              One-time RAGFlow installation
  init <name>        Create a new RAG project
  resume <name>      Resume a suspended/thawed project
  suspend            Suspend the active project
  freeze <name>      Export project to disk, free RAGFlow resources
  thaw <name>        Re-import a frozen project
  close              Generate bibliography and archive
  delete <name>      Delete a project (no artifact)
  list               List all RAG projects
  status             Show current project status
  up                 Start RAGFlow containers
  down               Stop RAGFlow containers
  nuke --confirm     Delete all RAGFlow data
  help               Show this help
EOF
}
```

- [ ] **Step 7: Write bats tests**

Create `tests/unit/rag_test.bats`:

```bash
#!/usr/bin/env bats

setup() {
    # Source the vamp script for function access
    export VAMP_DIR=".vamp"
    export HOME="$BATS_TMPDIR"
    mkdir -p "$HOME/.config/vamp/ragflow"
}

@test "show_rag_help outputs usage" {
    source bin/vamp
    run show_rag_help
    [ "$status" -eq 0 ]
    [[ "$output" == *"Usage: vamp rag"* ]]
}

@test "rag_list with no registry shows message" {
    source bin/vamp
    run rag_list
    [ "$status" -eq 0 ]
    [[ "$output" == *"No RAG projects"* ]]
}

@test "rag_up without setup shows error" {
    source bin/vamp
    run rag_up
    [ "$status" -eq 1 ]
    [[ "$output" == *"not set up"* ]]
}
```

- [ ] **Step 8: Run tests**

```bash
./tests/run_tests.sh tests/unit/rag_test.bats
```

Expected: All PASS

- [ ] **Step 9: Commit**

```bash
git add bin/vamp tests/unit/rag_test.bats
git commit -m "feat(rag): add vamp rag CLI subcommands and watcher integration"
```

---

## Phase 5: Integration

### Task 9: Install Script Updates

**Files:**
- Modify: `install.sh` — copy rag/ directory to install location

- [ ] **Step 1: Add rag file copying to install.sh**

In the install script's file-copying section, add:

```bash
# Copy RAG files
mkdir -p "$INSTALL_DIR/rag/mcp"
cp -r rag/docker-compose.yml "$INSTALL_DIR/rag/"
cp -r rag/mcp/ "$INSTALL_DIR/rag/mcp/"
```

Where `$INSTALL_DIR` is `~/.local/share/vamp`.

- [ ] **Step 2: Commit**

```bash
git add install.sh
git commit -m "feat(rag): add RAG files to install script"
```

---

### Task 10: MCP Registration

**Files:**
- Document the MCP config entry (no automatic modification of settings files)

- [ ] **Step 1: Add MCP registration to `vamp rag setup`**

At the end of `rag_setup()`, print the MCP config that needs to be added:

```bash
echo ""
echo "Add this to your .claude/settings.local.json:"
echo ""
cat <<EOF
{
  "mcpServers": {
    "vamp-rag": {
      "command": "$HOME/.local/share/vamp/vamp-rag-mcp/.venv/bin/python",
      "args": ["-m", "vamp_rag_mcp"],
      "env": {
        "RAGFLOW_API_URL": "http://localhost:9380",
        "VAMP_RAG_CONFIG": "$HOME/.config/vamp/ragflow"
      }
    }
  }
}
EOF
```

Per the user's memory preferences, we do not automatically modify Claude Code settings. The setup command prints the config for the user to add manually.

- [ ] **Step 2: Commit**

```bash
git add bin/vamp
git commit -m "feat(rag): print MCP config during setup for manual registration"
```

---

### Task 11: Claude Code Skills

**Files:**
- Create: 3 skill files (location depends on user's skill directory structure)

- [ ] **Step 1: Determine skill directory**

Check where superpowers skills are stored and follow the same pattern for vamp-rag skills. Skills are typically markdown files with frontmatter.

- [ ] **Step 2: Write rag-research-ingest skill**

```markdown
---
name: rag-research-ingest
description: Auto-ingest research documents into RAG when Claude performs research
---

When you retrieve useful research content (papers, web results, documents), ingest it into the active RAG project using the vamp-rag MCP tools.

## When to trigger
- After downloading a paper via paper-search, arxiv, or biorxiv tools
- After a web search returns substantive research content
- When the user provides a document for analysis
- When reading a local PDF, CSV, or markdown file for research

## Workflow
1. Check if a RAG project is active: call `rag_status`
2. If no active project, skip ingestion silently
3. For files: call `rag_ingest` with the file path
4. For web content: call `rag_ingest_text` with the content and source URL
5. Extract metadata when possible (title, authors, DOI) and pass to ingestion

## Do NOT trigger when
- No RAG project is active
- The document is code (not research)
- The content is transient (error messages, status output)
```

- [ ] **Step 3: Write rag-query skill**

```markdown
---
name: rag-query
description: Query RAG for previously ingested research instead of re-reading documents
---

When you need to reference previously ingested research material, query the RAG instead of re-reading full documents or re-fetching from the web.

## When to trigger
- User asks to synthesize, compare, or summarize research
- You need to cite a previously read paper
- Cross-document reasoning is needed
- The user references content that was previously ingested

## Workflow
1. Call `rag_status` to confirm an active project
2. For broad questions: call `rag_query` with the question
3. For single-document questions: call `rag_query_document` with document name and question
4. Include citations in your response using the returned metadata:
   - Author, year, page number, section
   - Format: "Smith et al. (2025), p. 12"
5. If a chunk is highly relevant but you need more context, call `rag_get_chunk` with the chunk ID

## Citation format
Always cite sources when using RAG-retrieved content. Use inline citations:
- "The folding rate was 3.2 μs⁻¹ (Smith et al., 2025, p. 12)"
- For multiple sources: "(Smith, 2025; Chen, 2024)"
```

- [ ] **Step 4: Write rag-manage skill**

```markdown
---
name: rag-manage
description: Manage RAG project lifecycle (init, resume, freeze, close)
---

Help the user manage RAG projects using the vamp-rag MCP tools.

## When to trigger
- User says "start a RAG project", "init RAG", "enable RAG"
- User says "close the RAG", "archive research", "generate bibliography"
- User says "freeze/thaw/suspend/resume" a RAG project
- User asks about RAG project status or lists

## Workflow

### Init
1. Ask for project name if not provided
2. Call `rag_init_project` with the name
3. Confirm creation and show status

### Close
1. Call `rag_bibliography` to generate artifacts
2. Show the user what will be generated
3. Ask if they want to delete the dataset (free space) or keep it (suspended)
4. Call `rag_close_project` with their choice

### Freeze
1. Explain: "Freezing exports the dataset to disk and frees RAGFlow resources. Thawing takes a few minutes to re-import."
2. Call `rag_freeze_project`
3. Report the frozen export size

### Status
1. Call `rag_status` and `rag_list_projects`
2. Present in a readable format
```

- [ ] **Step 5: Commit**

```bash
git add <skill-files>
git commit -m "feat(rag): add Claude Code skills for RAG workflow"
```

---

### Task 12: Documentation Updates

**Files:**
- Modify: `CLAUDE.md` — add RAG section
- Modify: `README.md` — add RAG section (if exists)

- [ ] **Step 1: Add RAG section to CLAUDE.md**

Add after the Multi-Agent Mode section:

```markdown
## RAG Integration

Vamp integrates with RAGFlow for persistent, local document retrieval-augmented generation.

### Setup

\`\`\`bash
vamp rag setup     # One-time: install RAGFlow Docker containers + MCP
\`\`\`

### Workflow

\`\`\`bash
vamp rag init <name>      # Create a RAG project for your research
# ... do research, documents auto-ingest via MCP ...
vamp rag status           # Check project state
vamp rag close            # Generate bibliography, archive project
\`\`\`

### Commands

| Command | Description |
|---------|-------------|
| `vamp rag setup` | One-time installation |
| `vamp rag init <name>` | Create new project |
| `vamp rag resume <name>` | Resume suspended project |
| `vamp rag suspend` | Suspend active project |
| `vamp rag freeze <name>` | Export to disk, free resources |
| `vamp rag thaw <name>` | Re-import frozen project |
| `vamp rag close` | Generate bibliography + archive |
| `vamp rag list` | List all projects |
| `vamp rag status` | Current project status |
| `vamp rag up/down` | Start/stop RAGFlow containers |
\`\`\`
```

- [ ] **Step 2: Update sidebar tab documentation**

In CLAUDE.md, update the sidebar description to show 6 tabs with `files` replaced by `rag`:
- `5:files` → `5:rag`

- [ ] **Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: add RAG integration documentation"
```

---

## Phase 6: End-to-End Testing

### Task 13: Integration Test

**Files:**
- Create: `tests/integration/rag_test.bats`

- [ ] **Step 1: Write integration test**

Create `tests/integration/rag_test.bats` that tests the full flow (requires Docker):

```bash
#!/usr/bin/env bats

# Skip if Docker is not available
setup() {
    if ! docker info >/dev/null 2>&1; then
        skip "Docker not available"
    fi
    export VAMP_DIR=".vamp"
    export TEST_DIR="$BATS_TMPDIR/rag-test-$$"
    mkdir -p "$TEST_DIR/.vamp"
    export HOME="$BATS_TMPDIR"
    mkdir -p "$HOME/.config/vamp/ragflow"
}

teardown() {
    rm -rf "$TEST_DIR"
}

@test "rag list with empty registry" {
    source bin/vamp
    run rag_list
    [ "$status" -eq 0 ]
}

@test "rag help shows all commands" {
    source bin/vamp
    run show_rag_help
    [[ "$output" == *"setup"* ]]
    [[ "$output" == *"init"* ]]
    [[ "$output" == *"freeze"* ]]
    [[ "$output" == *"close"* ]]
}

@test "update_rag_data writes valid JSON" {
    source bin/vamp
    mkdir -p "$TEST_DIR/.vamp"
    (cd "$TEST_DIR" && update_rag_data "$TEST_DIR") || true
    if [ -f "$TEST_DIR/.vamp/rag.json" ]; then
        run jq '.' "$TEST_DIR/.vamp/rag.json"
        [ "$status" -eq 0 ]
    fi
}
```

- [ ] **Step 2: Run tests**

```bash
./tests/run_tests.sh tests/integration/rag_test.bats
```

- [ ] **Step 3: Commit**

```bash
git add tests/integration/rag_test.bats
git commit -m "test(rag): add integration tests for RAG CLI"
```

---

## Execution Order Summary

| Phase | Tasks | Dependencies |
|-------|-------|-------------|
| 1: Docker | Task 1 (compose template) | None |
| 2: MCP Server | Tasks 2-5 (client, state, bibliography, server) | None (can parallel with Phase 1) |
| 3: Sidebar | Tasks 6-7 (state structs, RAG tab) | None (can parallel with Phases 1-2) |
| 4: CLI | Task 8 (vamp rag commands + watcher) | Needs Phase 1 template |
| 5: Integration | Tasks 9-12 (install, MCP reg, skills, docs) | Needs Phases 1-4 |
| 6: Testing | Task 13 (e2e tests) | Needs all phases |

**Parallelizable:** Phases 1, 2, and 3 have no dependencies on each other and can be built simultaneously by separate agents.
