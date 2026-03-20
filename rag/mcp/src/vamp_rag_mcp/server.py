"""VampRagServer — MCP server wiring RAGFlowClient, ProjectRegistry, and bibliography.

Provides 18 tool handlers for document management, retrieval, project lifecycle,
and bibliography generation.  The ``register_tools`` method registers all tools
on a FastMCP server instance.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ragflow_client import RAGFlowClient, RAGFlowError
from .state import ProjectRegistry
from .bibliography import extract_bibtex_key, generate_bibtex, generate_markdown


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class VampRagServer:
    """Core server that implements all MCP tool handlers.

    Parameters
    ----------
    ragflow:
        RAGFlowClient instance for communicating with RAGFlow.
    registry:
        ProjectRegistry instance for project state management.
    """

    def __init__(
        self,
        ragflow: RAGFlowClient,
        registry: ProjectRegistry,
    ) -> None:
        self._ragflow = ragflow
        self._registry = registry
        self._active_project: Optional[str] = None
        self._active_dataset_id: Optional[str] = None
        self._recent_queries: List[str] = []

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _require_active(self) -> Optional[Dict[str, Any]]:
        """Return an error dict if no active project, else None."""
        if self._active_project is None or self._active_dataset_id is None:
            return {
                "error": "no_active_project",
                "message": "No active RAG project. Use rag_init_project or rag_resume_project first.",
            }
        return None

    async def _require_healthy(self) -> Optional[Dict[str, Any]]:
        """Return an error dict if RAGFlow is unreachable, else None."""
        if not await self._ragflow.health_check():
            return {
                "error": "ragflow_unavailable",
                "message": "RAGFlow server is not reachable. Check that it is running.",
            }
        return None

    # ------------------------------------------------------------------
    # Project Lifecycle
    # ------------------------------------------------------------------

    async def handle_rag_status(self) -> Dict[str, Any]:
        """Current project info + health."""
        healthy = await self._ragflow.health_check()
        project_info = None
        if self._active_project:
            project_info = self._registry.get_project(self._active_project)
        return {
            "active_project": self._active_project,
            "active_dataset_id": self._active_dataset_id,
            "ragflow_healthy": healthy,
            "project": project_info,
            "recent_queries": self._recent_queries[-10:],
        }

    async def handle_rag_list_projects(self) -> Dict[str, Any]:
        """All projects across all states."""
        return {
            "projects": self._registry.list_projects(),
            "active_project": self._active_project,
        }

    async def handle_rag_init_project(self, name: str) -> Dict[str, Any]:
        """Create new project (dataset + registry entry)."""
        err = await self._require_healthy()
        if err:
            return err

        # Check if project already exists
        existing = self._registry.get_project(name)
        if existing:
            return {
                "error": "project_exists",
                "message": f"Project '{name}' already exists. Use rag_resume_project to reactivate.",
            }

        # Create dataset in RAGFlow
        try:
            dataset = await self._ragflow.create_dataset(
                name=f"vamp-rag-{name}",
                description=f"Vamp RAG project: {name}",
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        dataset_id = dataset["id"]

        # Register in state
        project = self._registry.add_project(name, dataset_id)

        # Set as active
        self._active_project = name
        self._active_dataset_id = dataset_id

        return project

    async def handle_rag_resume_project(self, name: str) -> Dict[str, Any]:
        """Resume a suspended project."""
        err = await self._require_healthy()
        if err:
            return err

        project = self._registry.get_project(name)
        if not project:
            return {"error": "project_not_found", "message": f"Project '{name}' not found."}

        self._active_project = name
        self._active_dataset_id = project["dataset_id"]
        self._registry.update_status(name, "active")

        return project

    async def handle_rag_suspend_project(self) -> Dict[str, Any]:
        """Suspend active project."""
        err = self._require_active()
        if err:
            return err

        name = self._active_project
        self._registry.update_status(name, "suspended")
        self._active_project = None
        self._active_dataset_id = None

        return {"status": "suspended", "project": name}

    async def handle_rag_freeze_project(self, name: str) -> Dict[str, Any]:
        """Freeze project to disk (placeholder)."""
        project = self._registry.get_project(name)
        if not project:
            return {"error": "project_not_found", "message": f"Project '{name}' not found."}

        self._registry.update_status(name, "frozen")

        # If this was the active project, deactivate it
        if self._active_project == name:
            self._active_project = None
            self._active_dataset_id = None

        return {"status": "frozen", "project": name, "message": "Freeze placeholder — export logic not yet implemented."}

    async def handle_rag_thaw_project(self, name: str) -> Dict[str, Any]:
        """Thaw project from disk (placeholder)."""
        err = await self._require_healthy()
        if err:
            return err

        project = self._registry.get_project(name)
        if not project:
            return {"error": "project_not_found", "message": f"Project '{name}' not found."}

        self._registry.update_status(name, "active")
        self._active_project = name
        self._active_dataset_id = project["dataset_id"]

        return {"status": "active", "project": name, "message": "Thaw placeholder — import logic not yet implemented."}

    async def handle_rag_close_project(self, delete_dataset: bool = True) -> Dict[str, Any]:
        """Generate bibliography + archive, optionally delete dataset."""
        err = self._require_active()
        if err:
            return err

        name = self._active_project
        dataset_id = self._active_dataset_id

        # Generate bibliography
        bib_result = await self._generate_bibliography_data()

        # Update status
        self._registry.update_status(name, "closed")

        # Optionally delete dataset
        if delete_dataset:
            try:
                await self._ragflow.delete_dataset(dataset_id)
            except (RAGFlowError, Exception):
                pass  # Best effort

        self._active_project = None
        self._active_dataset_id = None

        return {
            "status": "closed",
            "project": name,
            "delete_dataset": delete_dataset,
            "bibliography": bib_result,
        }

    # ------------------------------------------------------------------
    # Document Management
    # ------------------------------------------------------------------

    async def handle_rag_ingest(self, file_path: str) -> Dict[str, Any]:
        """Upload document to active dataset."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        path = Path(file_path)
        if not path.exists():
            return {"error": "file_not_found", "message": f"File not found: {file_path}"}

        content = path.read_bytes()
        filename = path.name

        try:
            docs = await self._ragflow.upload_document(
                dataset_id=self._active_dataset_id,
                filename=filename,
                content=content,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        return {"documents": docs, "file": filename}

    async def handle_rag_ingest_text(self, text: str, source: str) -> Dict[str, Any]:
        """Ingest raw text with source label."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        try:
            docs = await self._ragflow.ingest_text(
                dataset_id=self._active_dataset_id,
                text=text,
                source_label=source,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        return {"documents": docs, "source": source}

    async def handle_rag_list_documents(self) -> Dict[str, Any]:
        """List documents in active dataset."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        try:
            docs = await self._ragflow.list_documents(dataset_id=self._active_dataset_id)
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        return {"documents": docs, "total": len(docs)}

    async def handle_rag_delete_document(self, document_id: str) -> Dict[str, Any]:
        """Delete a document."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        try:
            await self._ragflow.delete_document(
                dataset_id=self._active_dataset_id,
                doc_id=document_id,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        return {"deleted": document_id}

    async def handle_rag_update_metadata(
        self,
        document_id: str,
        title: str = "",
        authors: str = "",
        year: str = "",
        doi: str = "",
        journal: str = "",
    ) -> Dict[str, Any]:
        """Update document metadata."""
        err = self._require_active()
        if err:
            return err

        metadata: Dict[str, Any] = {}
        if title:
            metadata["title"] = title
        if authors:
            metadata["authors"] = authors
        if year:
            metadata["year"] = year
        if doi:
            metadata["doi"] = doi
        if journal:
            metadata["journal"] = journal

        if not metadata:
            return {"error": "no_metadata", "message": "No metadata fields provided."}

        err = await self._require_healthy()
        if err:
            return err

        try:
            await self._ragflow.update_document_metadata(
                dataset_id=self._active_dataset_id,
                document_id=document_id,
                metadata=metadata,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        return {"updated": document_id, "metadata": metadata}

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    async def handle_rag_query(self, question: str, top_k: int = 5) -> Dict[str, Any]:
        """Semantic search across active dataset, return chunks with citations."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        try:
            result = await self._ragflow.query(
                question=question,
                dataset_ids=[self._active_dataset_id],
                page_size=top_k,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        # Track query
        self._recent_queries.append(question)
        if len(self._recent_queries) > 100:
            self._recent_queries = self._recent_queries[-100:]

        # Format chunks with citations
        chunks = []
        for chunk in result.get("chunks", []):
            source = chunk.get("document_keyword", chunk.get("docnm_kwd", "unknown"))
            # Extract page from positions if available
            positions = chunk.get("positions", [])
            page = positions[0][0] if positions and positions[0] else None

            # Build citation info
            bibtex_key = extract_bibtex_key("", "", source)
            formatted_cite = source
            if page:
                formatted_cite = f"{source}, p. {page}"

            chunks.append({
                "content": chunk.get("content", ""),
                "source": source,
                "page": page,
                "section": chunk.get("important_keywords", None),
                "relevance": chunk.get("similarity", None),
                "chunk_id": chunk.get("chunk_id", chunk.get("id", "")),
                "citation": {
                    "bibtex_key": bibtex_key,
                    "formatted": formatted_cite,
                },
            })

        return {
            "chunks": chunks,
            "query": question,
            "total_results": result.get("total", len(chunks)),
        }

    async def handle_rag_query_document(
        self, document_id: str, question: str
    ) -> Dict[str, Any]:
        """Query within a specific document."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        try:
            result = await self._ragflow.query_document(
                question=question,
                dataset_id=self._active_dataset_id,
                document_id=document_id,
            )
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        chunks = result.get("chunks", [])
        return {
            "chunks": chunks,
            "query": question,
            "document_id": document_id,
            "total_results": result.get("total", len(chunks)),
        }

    async def handle_rag_get_chunk(self, chunk_id: str) -> Dict[str, Any]:
        """Retrieve a specific chunk.

        Note: RAGFlow's get_chunk needs dataset_id and document_id, which we
        don't have from just a chunk_id.  This searches across documents in the
        active dataset to find it.  For a more efficient lookup, the caller
        should use rag_query_document with the known document_id.
        """
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        # We need to search for the chunk across documents
        # First list documents, then try each one
        try:
            docs = await self._ragflow.list_documents(dataset_id=self._active_dataset_id)
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        for doc in docs:
            try:
                chunk = await self._ragflow.get_chunk(
                    dataset_id=self._active_dataset_id,
                    document_id=doc["id"],
                    chunk_id=chunk_id,
                )
                return {"chunk": chunk}
            except RAGFlowError:
                continue

        return {"error": "chunk_not_found", "message": f"Chunk '{chunk_id}' not found in active dataset."}

    # ------------------------------------------------------------------
    # Bibliography
    # ------------------------------------------------------------------

    async def _generate_bibliography_data(self) -> Dict[str, Any]:
        """Internal helper: generate bibliography for the active project."""
        try:
            docs = await self._ragflow.list_documents(dataset_id=self._active_dataset_id)
        except (RAGFlowError, Exception):
            docs = []

        bibtex = generate_bibtex(docs)
        return {"bibtex": bibtex, "document_count": len(docs)}

    async def handle_rag_bibliography(self) -> Dict[str, Any]:
        """Generate bibliography from current dataset."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        return await self._generate_bibliography_data()

    async def handle_rag_citation(self, document_id: str) -> Dict[str, Any]:
        """Get formatted citation for one document."""
        err = self._require_active()
        if err:
            return err

        err = await self._require_healthy()
        if err:
            return err

        # Find the document in the listing
        try:
            docs = await self._ragflow.list_documents(dataset_id=self._active_dataset_id)
        except RAGFlowError as e:
            return {"error": "ragflow_error", "message": str(e)}

        doc = None
        for d in docs:
            if d.get("id") == document_id:
                doc = d
                break

        if not doc:
            return {"error": "document_not_found", "message": f"Document '{document_id}' not found."}

        # Generate single-document bibtex
        bibtex = generate_bibtex([doc])
        meta = doc.get("metadata", {}) or {}
        key = extract_bibtex_key(
            meta.get("authors", ""),
            meta.get("year", ""),
            meta.get("title", doc.get("name", "")),
        )
        return {
            "document_id": document_id,
            "bibtex_key": key,
            "bibtex": bibtex,
        }

    # ------------------------------------------------------------------
    # Tool registration
    # ------------------------------------------------------------------

    def register_tools(self, app: Any) -> None:
        """Register all 18 tools on a FastMCP server instance.

        Parameters
        ----------
        app:
            A ``mcp.server.fastmcp.FastMCP`` instance.
        """
        server = self  # capture for closures

        @app.tool()
        async def rag_status() -> dict:
            """Get current RAG project status and health information."""
            return await server.handle_rag_status()

        @app.tool()
        async def rag_list_projects() -> dict:
            """List all RAG projects across all states."""
            return await server.handle_rag_list_projects()

        @app.tool()
        async def rag_init_project(name: str) -> dict:
            """Create a new RAG project with a dataset."""
            return await server.handle_rag_init_project(name)

        @app.tool()
        async def rag_resume_project(name: str) -> dict:
            """Resume a suspended RAG project."""
            return await server.handle_rag_resume_project(name)

        @app.tool()
        async def rag_suspend_project() -> dict:
            """Suspend the active RAG project."""
            return await server.handle_rag_suspend_project()

        @app.tool()
        async def rag_freeze_project(name: str) -> dict:
            """Freeze a RAG project to disk for archival."""
            return await server.handle_rag_freeze_project(name)

        @app.tool()
        async def rag_thaw_project(name: str) -> dict:
            """Thaw a frozen RAG project from disk."""
            return await server.handle_rag_thaw_project(name)

        @app.tool()
        async def rag_close_project(delete_dataset: bool = True) -> dict:
            """Close the active RAG project, generate bibliography, optionally delete dataset."""
            return await server.handle_rag_close_project(delete_dataset)

        @app.tool()
        async def rag_ingest(file_path: str) -> dict:
            """Upload a document file to the active RAG dataset."""
            return await server.handle_rag_ingest(file_path)

        @app.tool()
        async def rag_ingest_text(text: str, source: str) -> dict:
            """Ingest raw text with a source label into the active RAG dataset."""
            return await server.handle_rag_ingest_text(text, source)

        @app.tool()
        async def rag_list_documents() -> dict:
            """List all documents in the active RAG dataset."""
            return await server.handle_rag_list_documents()

        @app.tool()
        async def rag_delete_document(document_id: str) -> dict:
            """Delete a document from the active RAG dataset."""
            return await server.handle_rag_delete_document(document_id)

        @app.tool()
        async def rag_update_metadata(
            document_id: str,
            title: str = "",
            authors: str = "",
            year: str = "",
            doi: str = "",
            journal: str = "",
        ) -> dict:
            """Update metadata fields on a document in the active RAG dataset."""
            return await server.handle_rag_update_metadata(
                document_id, title, authors, year, doi, journal
            )

        @app.tool()
        async def rag_query(question: str, top_k: int = 5) -> dict:
            """Semantic search across the active RAG dataset. Returns chunks with citations."""
            return await server.handle_rag_query(question, top_k)

        @app.tool()
        async def rag_query_document(document_id: str, question: str) -> dict:
            """Search within a specific document in the active RAG dataset."""
            return await server.handle_rag_query_document(document_id, question)

        @app.tool()
        async def rag_get_chunk(chunk_id: str) -> dict:
            """Retrieve a specific chunk by ID from the active RAG dataset."""
            return await server.handle_rag_get_chunk(chunk_id)

        @app.tool()
        async def rag_bibliography() -> dict:
            """Generate a BibTeX bibliography from the active RAG dataset."""
            return await server.handle_rag_bibliography()

        @app.tool()
        async def rag_citation(document_id: str) -> dict:
            """Get a formatted BibTeX citation for a specific document."""
            return await server.handle_rag_citation(document_id)
