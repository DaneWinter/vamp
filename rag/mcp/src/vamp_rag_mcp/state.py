"""Project state management for vamp-rag-mcp.

Manages ~/.config/vamp/ragflow/projects.json (or a configurable config_dir)
with atomic writes, name validation, lockfile management, and rag.json output.
"""

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Name validation: starts with alnum, then up to 63 more alnum/_/-
_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

SCHEMA_VERSION = 1


def _now_iso() -> str:
    """Return current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _is_pid_running(pid: int) -> bool:
    """Return True if a process with the given PID is currently running."""
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, OSError):
        return False


class ProjectRegistry:
    """Manages the vamp-rag project registry stored in projects.json.

    Parameters
    ----------
    config_dir:
        Root config directory.  Defaults to ``~/.config/vamp``.
        The registry file is written to ``{config_dir}/ragflow/projects.json``.
        Lockfiles live in ``{config_dir}/ragflow/locks/``.
    """

    def __init__(self, config_dir: Optional[Path] = None) -> None:
        if config_dir is None:
            config_dir = Path.home() / ".config" / "vamp"
        self._config_dir = Path(config_dir)
        self._ragflow_dir = self._config_dir / "ragflow"
        self._projects_file = self._ragflow_dir / "projects.json"
        self._locks_dir = self._ragflow_dir / "locks"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self) -> Dict[str, Any]:
        """Load the projects file, returning the parsed dict (or defaults)."""
        if not self._projects_file.exists():
            return {"schema_version": SCHEMA_VERSION, "projects": []}
        try:
            return json.loads(self._projects_file.read_text())
        except (json.JSONDecodeError, OSError):
            return {"schema_version": SCHEMA_VERSION, "projects": []}

    def _save(self, data: Dict[str, Any]) -> None:
        """Atomically write *data* to the projects file."""
        self._ragflow_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=self._ragflow_dir, suffix=".tmp", prefix="projects_"
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            os.replace(tmp_path, self._projects_file)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    @staticmethod
    def _validate_name(name: str) -> None:
        """Raise ValueError if *name* is not a valid project name."""
        if not name or not _NAME_RE.match(name):
            raise ValueError(
                f"Invalid project name {name!r}. "
                "Must match ^[a-zA-Z0-9][a-zA-Z0-9_-]{{0,63}}$"
            )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return a list of all project dicts."""
        return self._load()["projects"]

    def get_project(self, name: str) -> Optional[Dict[str, Any]]:
        """Return the project dict for *name*, or None if not found."""
        for p in self._load()["projects"]:
            if p["name"] == name:
                return p
        return None

    def add_project(self, name: str, dataset_id: str) -> Dict[str, Any]:
        """Add a new project to the registry.

        Parameters
        ----------
        name:
            Project name (validated against the allowed regex).
        dataset_id:
            RAGFlow dataset ID for this project.

        Returns
        -------
        Dict[str, Any]
            The newly created project dict.
        """
        self._validate_name(name)
        data = self._load()
        now = _now_iso()
        project: Dict[str, Any] = {
            "name": name,
            "dataset_id": dataset_id,
            "created_at": now,
            "last_active": now,
            "status": "active",
            "doc_count": 0,
            "size_mb": 0,
        }
        data["projects"].append(project)
        self._save(data)
        return project

    def update_status(self, name: str, status: str) -> None:
        """Update the *status* field and *last_active* timestamp of a project."""
        data = self._load()
        for p in data["projects"]:
            if p["name"] == name:
                p["status"] = status
                p["last_active"] = _now_iso()
                break
        self._save(data)

    def update_project(self, name: str, **kwargs: Any) -> None:
        """Update arbitrary fields on a project by *name*."""
        data = self._load()
        for p in data["projects"]:
            if p["name"] == name:
                p.update(kwargs)
                break
        self._save(data)

    def remove_project(self, name: str) -> None:
        """Remove project *name* from the registry (no-op if not found)."""
        data = self._load()
        data["projects"] = [p for p in data["projects"] if p["name"] != name]
        self._save(data)

    # ------------------------------------------------------------------
    # Lockfile management
    # ------------------------------------------------------------------

    def _lockfile_path(self, dataset_id: str) -> Path:
        return self._locks_dir / f"{dataset_id}.lock"

    def acquire_lock(self, dataset_id: str, project_path: str) -> None:
        """Write a PID lockfile for *dataset_id*.

        Parameters
        ----------
        dataset_id:
            The RAGFlow dataset ID being locked.
        project_path:
            The on-disk path of the project (stored in the lockfile for diagnostics).
        """
        self._locks_dir.mkdir(parents=True, exist_ok=True)
        lockfile = self._lockfile_path(dataset_id)
        payload = {"pid": os.getpid(), "project_path": project_path}
        # Atomic write
        fd, tmp_path = tempfile.mkstemp(dir=self._locks_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(payload, f)
            os.replace(tmp_path, lockfile)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def release_lock(self, dataset_id: str) -> None:
        """Delete the lockfile for *dataset_id* (no-op if it does not exist)."""
        lockfile = self._lockfile_path(dataset_id)
        try:
            lockfile.unlink()
        except FileNotFoundError:
            pass

    def is_locked(self, dataset_id: str) -> bool:
        """Return True if an active lock exists for *dataset_id*.

        Stale locks (PID no longer running) are cleaned up automatically.
        """
        lockfile = self._lockfile_path(dataset_id)
        if not lockfile.exists():
            return False
        try:
            data = json.loads(lockfile.read_text())
            pid = int(data["pid"])
        except (json.JSONDecodeError, KeyError, ValueError, OSError):
            # Corrupt lockfile — treat as stale
            try:
                lockfile.unlink()
            except OSError:
                pass
            return False

        if _is_pid_running(pid):
            return True

        # Stale lock — clean up and report as unlocked
        try:
            lockfile.unlink()
        except OSError:
            pass
        return False

    # ------------------------------------------------------------------
    # rag.json writer
    # ------------------------------------------------------------------

    def write_rag_json(
        self,
        output_path: Path,
        active_project: Optional[str],
        documents: List[Dict[str, Any]],
        recent_queries: List[str],
        ragflow_healthy: bool,
    ) -> None:
        """Write a rag.json status file for the vamp sidebar.

        Parameters
        ----------
        output_path:
            Destination path for the JSON file.
        active_project:
            Name of the currently active project (or None).
        documents:
            List of document dicts for the active project.
        recent_queries:
            List of recent query strings.
        ragflow_healthy:
            Whether the RAGFlow backend is reachable.
        """
        output_path = Path(output_path)
        data: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "active_project": active_project,
            "ragflow_healthy": ragflow_healthy,
            "projects": self.list_projects(),
            "documents": documents,
            "recent_queries": recent_queries,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=output_path.parent, suffix=".tmp", prefix="rag_"
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            os.replace(tmp_path, output_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
