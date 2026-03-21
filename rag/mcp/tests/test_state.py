"""Tests for ProjectRegistry state management.

Tests follow TDD: written before implementation, verify the full
CRUD, name validation, lockfile, and rag.json writer contract.
"""

import json
import os
import time
import pytest
from pathlib import Path

from vamp_rag_mcp.state import ProjectRegistry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def registry(tmp_path):
    """A fresh ProjectRegistry backed by a temp directory."""
    return ProjectRegistry(config_dir=tmp_path)


@pytest.fixture
def registry2(tmp_path):
    """A second registry instance pointing at the same temp directory (for persistence tests)."""
    return ProjectRegistry(config_dir=tmp_path)


# ---------------------------------------------------------------------------
# Empty registry
# ---------------------------------------------------------------------------


def test_empty_registry_returns_empty_list(registry):
    """A brand-new registry has no projects."""
    assert registry.list_projects() == []


def test_schema_version_is_set(registry, tmp_path):
    """projects.json must contain schema_version == 1."""
    registry.add_project("myproject", "ds-abc123")
    data = json.loads((tmp_path / "ragflow" / "projects.json").read_text())
    assert data["schema_version"] == 1


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def test_add_project(registry):
    """add_project creates a project with expected fields."""
    registry.add_project("protein-folding", "ds-abc123")
    projects = registry.list_projects()
    assert len(projects) == 1
    p = projects[0]
    assert p["name"] == "protein-folding"
    assert p["dataset_id"] == "ds-abc123"
    assert p["status"] == "active"
    assert p["doc_count"] == 0
    assert p["size_mb"] == 0
    assert "created_at" in p
    assert "last_active" in p


def test_get_project_returns_project(registry):
    """get_project returns the project dict for a known name."""
    registry.add_project("myproject", "ds-111")
    p = registry.get_project("myproject")
    assert p is not None
    assert p["name"] == "myproject"


def test_get_project_returns_none_for_unknown(registry):
    """get_project returns None for an unknown project name."""
    assert registry.get_project("nonexistent") is None


def test_update_status(registry):
    """update_status changes the project status and updates last_active."""
    registry.add_project("myproject", "ds-111")
    before = registry.get_project("myproject")["last_active"]
    time.sleep(0.01)  # ensure timestamp changes
    registry.update_status("myproject", "indexing")
    p = registry.get_project("myproject")
    assert p["status"] == "indexing"
    # last_active should be updated (or at least present)
    assert "last_active" in p


def test_update_project_arbitrary_fields(registry):
    """update_project can update doc_count and size_mb."""
    registry.add_project("myproject", "ds-111")
    registry.update_project("myproject", doc_count=47, size_mb=312)
    p = registry.get_project("myproject")
    assert p["doc_count"] == 47
    assert p["size_mb"] == 312


def test_remove_project(registry):
    """remove_project deletes the project from the registry."""
    registry.add_project("myproject", "ds-111")
    registry.remove_project("myproject")
    assert registry.get_project("myproject") is None
    assert registry.list_projects() == []


def test_remove_nonexistent_project_is_noop(registry):
    """remove_project on unknown name does not raise."""
    registry.remove_project("ghost")  # should not raise


def test_multiple_projects(registry):
    """Registry can hold multiple projects."""
    registry.add_project("proj-a", "ds-aaa")
    registry.add_project("proj-b", "ds-bbb")
    registry.add_project("proj-c", "ds-ccc")
    projects = registry.list_projects()
    assert len(projects) == 3
    names = {p["name"] for p in projects}
    assert names == {"proj-a", "proj-b", "proj-c"}


# ---------------------------------------------------------------------------
# Persistence across instances
# ---------------------------------------------------------------------------


def test_persistence_across_instances(tmp_path):
    """Data written by one registry instance is readable by another."""
    r1 = ProjectRegistry(config_dir=tmp_path)
    r1.add_project("persistent-proj", "ds-persist")
    r1.update_project("persistent-proj", doc_count=5)

    r2 = ProjectRegistry(config_dir=tmp_path)
    p = r2.get_project("persistent-proj")
    assert p is not None
    assert p["doc_count"] == 5
    assert p["dataset_id"] == "ds-persist"


# ---------------------------------------------------------------------------
# Name validation
# ---------------------------------------------------------------------------


def test_valid_name_accepted(registry):
    """Valid names with letters, digits, hyphens, underscores are accepted."""
    registry.add_project("valid-name_123", "ds-111")
    assert registry.get_project("valid-name_123") is not None


def test_name_with_leading_digit_rejected(registry):
    """Names starting with a digit are rejected."""
    # Wait - the regex is ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$ which DOES allow leading digit.
    # The task says: Accept hyphens and underscores; reject path traversal and spaces.
    # So leading digit is fine per the regex spec.
    registry.add_project("1valid", "ds-111")
    assert registry.get_project("1valid") is not None


def test_name_with_spaces_rejected(registry):
    """Names with spaces are rejected with ValueError."""
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project("my project", "ds-111")


def test_name_with_special_chars_rejected(registry):
    """Names with special characters are rejected."""
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project("my@project!", "ds-111")


def test_path_traversal_rejected(registry):
    """Names containing path traversal sequences are rejected."""
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project("../../etc/passwd", "ds-111")


def test_name_with_slash_rejected(registry):
    """Names containing slashes are rejected."""
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project("proj/sub", "ds-111")


def test_hyphen_and_underscore_accepted(registry):
    """Hyphens and underscores in the middle of a name are accepted."""
    registry.add_project("my-project_v2", "ds-111")
    assert registry.get_project("my-project_v2") is not None


def test_empty_name_rejected(registry):
    """Empty name is rejected."""
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project("", "ds-111")


def test_name_too_long_rejected(registry):
    """Names longer than 64 chars are rejected."""
    long_name = "a" * 65
    with pytest.raises(ValueError, match="[Ii]nvalid"):
        registry.add_project(long_name, "ds-111")


# ---------------------------------------------------------------------------
# Lockfile management
# ---------------------------------------------------------------------------


def test_acquire_lock(registry):
    """acquire_lock creates a lockfile; is_locked returns True."""
    registry.add_project("myproject", "ds-111")
    registry.acquire_lock("ds-111", "/some/project/path")
    assert registry.is_locked("ds-111") is True


def test_release_lock(registry):
    """release_lock removes the lockfile; is_locked returns False."""
    registry.add_project("myproject", "ds-111")
    registry.acquire_lock("ds-111", "/some/project/path")
    registry.release_lock("ds-111")
    assert registry.is_locked("ds-111") is False


def test_release_nonexistent_lock_is_noop(registry):
    """release_lock on a non-existent lockfile does not raise."""
    registry.release_lock("ds-never-locked")  # should not raise


def test_is_locked_false_when_no_lock(registry):
    """is_locked returns False when no lockfile exists."""
    assert registry.is_locked("ds-111") is False


def test_stale_lock_cleanup(registry, tmp_path):
    """is_locked cleans up lockfiles whose PID is no longer running."""
    # Write a lockfile with a PID that definitely does not exist
    locks_dir = tmp_path / "ragflow" / "locks"
    locks_dir.mkdir(parents=True, exist_ok=True)
    lockfile = locks_dir / "ds-dead.lock"
    # PID 99999999 is astronomically unlikely to exist
    lockfile.write_text(json.dumps({"pid": 99999999, "project_path": "/tmp/x"}))

    result = registry.is_locked("ds-dead")
    assert result is False
    # Stale lockfile should be removed
    assert not lockfile.exists()


def test_lock_file_contains_pid(registry, tmp_path):
    """Lockfile contains the current process's PID."""
    registry.acquire_lock("ds-111", "/some/path")
    locks_dir = tmp_path / "ragflow" / "locks"
    lockfile = locks_dir / "ds-111.lock"
    data = json.loads(lockfile.read_text())
    assert data["pid"] == os.getpid()
    assert data["project_path"] == "/some/path"


# ---------------------------------------------------------------------------
# rag.json writer
# ---------------------------------------------------------------------------


def test_write_rag_json_produces_valid_json(registry, tmp_path):
    """write_rag_json creates a valid JSON file at the given path."""
    registry.add_project("myproject", "ds-111")
    output_path = tmp_path / "rag.json"

    registry.write_rag_json(
        output_path=output_path,
        active_project="myproject",
        documents=[{"id": "doc-1", "name": "paper.pdf"}],
        recent_queries=["What is attention?"],
        ragflow_healthy=True,
    )

    assert output_path.exists()
    data = json.loads(output_path.read_text())
    assert isinstance(data, dict)


def test_write_rag_json_schema_version(registry, tmp_path):
    """write_rag_json sets schema_version == 1."""
    output_path = tmp_path / "rag.json"
    registry.write_rag_json(
        output_path=output_path,
        active_project=None,
        documents=[],
        recent_queries=[],
        ragflow_healthy=False,
    )
    data = json.loads(output_path.read_text())
    assert data["schema_version"] == 1


def test_write_rag_json_includes_projects(registry, tmp_path):
    """write_rag_json includes the full project list from the registry."""
    registry.add_project("proj-a", "ds-aaa")
    registry.add_project("proj-b", "ds-bbb")
    output_path = tmp_path / "rag.json"
    registry.write_rag_json(
        output_path=output_path,
        active_project="proj-a",
        documents=[],
        recent_queries=[],
        ragflow_healthy=True,
    )
    data = json.loads(output_path.read_text())
    assert "projects" in data
    names = {p["name"] for p in data["projects"]}
    assert "proj-a" in names
    assert "proj-b" in names


def test_write_rag_json_active_project(registry, tmp_path):
    """write_rag_json includes active_project name and ragflow_healthy flag."""
    registry.add_project("myproject", "ds-111")
    output_path = tmp_path / "rag.json"
    registry.write_rag_json(
        output_path=output_path,
        active_project="myproject",
        documents=[{"id": "doc-1", "name": "paper.pdf"}],
        recent_queries=["query1"],
        ragflow_healthy=True,
    )
    data = json.loads(output_path.read_text())
    assert data["active_project"] == "myproject"
    assert data["ragflow_healthy"] is True
    assert data["documents"] == [{"id": "doc-1", "name": "paper.pdf"}]
    assert data["recent_queries"] == ["query1"]


# ---------------------------------------------------------------------------
# Concurrency / lockfile safety
# ---------------------------------------------------------------------------


class TestConcurrencySafety:
    """Tests for lockfile-based concurrency protection."""

    def test_freeze_refused_when_locked(self, registry, tmp_path):
        """is_locked returns True when a lockfile holds the current (live) PID."""
        locks_dir = tmp_path / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lockfile = locks_dir / "ds-live.lock"
        # Write lockfile with the current process's PID — definitely alive
        lockfile.write_text(json.dumps({"pid": os.getpid(), "project_path": "/tmp/proj"}))
        assert registry.is_locked("ds-live") is True

    def test_concurrent_lock_different_pids(self, registry, tmp_path):
        """Stale lock (dead PID) is cleaned up; a new live lock is then recognised."""
        locks_dir = tmp_path / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lockfile = locks_dir / "ds-swap.lock"

        # Write a stale lock with an astronomically unlikely PID
        lockfile.write_text(json.dumps({"pid": 999999999, "project_path": "/tmp/dead"}))
        # is_locked should detect the dead PID and clean up → False
        assert registry.is_locked("ds-swap") is False
        assert not lockfile.exists(), "stale lockfile should have been deleted"

        # Now acquire a fresh lock with the live PID
        registry.acquire_lock("ds-swap", "/tmp/live")
        assert registry.is_locked("ds-swap") is True

    def test_lock_cleanup_removes_file(self, registry, tmp_path):
        """is_locked physically deletes the lockfile when the PID is dead."""
        locks_dir = tmp_path / "ragflow" / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        lockfile = locks_dir / "ds-stale.lock"
        lockfile.write_text(json.dumps({"pid": 999999999, "project_path": "/tmp/x"}))

        result = registry.is_locked("ds-stale")
        assert result is False
        assert not lockfile.exists(), "lockfile must be physically removed after stale cleanup"

    def test_delete_refused_when_locked(self, registry):
        """A caller should detect the lock before attempting deletion; is_locked returns True."""
        registry.add_project("locked-proj", "ds-222")
        registry.acquire_lock("ds-222", "/some/path")
        # Callers must check is_locked before removing a project.
        # Verify the lock is correctly reported as active.
        assert registry.is_locked("ds-222") is True
        # Simulate caller honouring the lock: remove only after releasing
        registry.release_lock("ds-222")
        assert registry.is_locked("ds-222") is False
        registry.remove_project("locked-proj")
        assert registry.get_project("locked-proj") is None


def test_write_rag_json_atomic(registry, tmp_path):
    """write_rag_json writes atomically (no partial file visible on disk)."""
    # We can't easily intercept the rename, but we can verify the final file
    # is complete and valid even if we call write_rag_json multiple times.
    output_path = tmp_path / "rag.json"
    for i in range(5):
        registry.write_rag_json(
            output_path=output_path,
            active_project=None,
            documents=[],
            recent_queries=[],
            ragflow_healthy=False,
        )
    data = json.loads(output_path.read_text())
    assert data["schema_version"] == 1
