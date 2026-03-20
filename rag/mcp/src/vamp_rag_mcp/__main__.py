"""Entry point for vamp-rag-mcp server.

Reads configuration from environment variables and a .env file,
creates the RAGFlowClient and VampRagServer, registers tools on
a FastMCP server, and runs via stdio transport.

Environment variables:
    RAGFLOW_API_URL   — RAGFlow server URL (default: http://localhost:9380)
    VAMP_RAG_CONFIG   — Config directory containing .env with RAGFLOW_API_KEY
                        (default: ~/.config/vamp/ragflow)

The .env file at $VAMP_RAG_CONFIG/.env should contain:
    RAGFLOW_API_KEY=<your-api-key>
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .ragflow_client import RAGFlowClient
from .state import ProjectRegistry
from .server import VampRagServer


def _load_env_file(env_path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE .env file, ignoring comments and blanks."""
    result: dict[str, str] = {}
    if not env_path.exists():
        return result
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            result[key.strip()] = value.strip().strip("'\"")
    return result


def main() -> None:
    """Configure and run the vamp-rag-mcp server."""
    # Determine config directory
    config_dir_str = os.environ.get(
        "VAMP_RAG_CONFIG",
        str(Path.home() / ".config" / "vamp" / "ragflow"),
    )
    config_dir = Path(config_dir_str)

    # Load .env for API key
    env_vars = _load_env_file(config_dir / ".env")
    api_key = os.environ.get("RAGFLOW_API_KEY", env_vars.get("RAGFLOW_API_KEY", ""))

    # RAGFlow URL
    api_url = os.environ.get("RAGFLOW_API_URL", "http://localhost:9380")

    if not api_key:
        print(
            "Warning: No RAGFLOW_API_KEY found. Set it in "
            f"{config_dir / '.env'} or as an environment variable.",
            file=sys.stderr,
        )

    # Create components
    ragflow = RAGFlowClient(base_url=api_url, api_key=api_key)
    registry = ProjectRegistry(config_dir=config_dir.parent)  # ~/.config/vamp
    server = VampRagServer(ragflow=ragflow, registry=registry)

    # Create MCP server and register tools
    app = FastMCP(
        name="vamp-rag",
        instructions=(
            "RAG (Retrieval-Augmented Generation) tools for managing research "
            "documents via RAGFlow. Use rag_init_project to start, rag_ingest "
            "to add documents, rag_query to search, and rag_bibliography to "
            "generate citations."
        ),
    )
    server.register_tools(app)

    # Run via stdio transport
    app.run(transport="stdio")


if __name__ == "__main__":
    main()
