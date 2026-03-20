# RAGFlow Sidecar for Vamp — Design Spec

**Date:** 2026-03-20
**Status:** Draft
**Branch:** vamp2

## Problem

Claude Code has excellent research retrieval tools but no persistent memory across sessions. When researching, documents are read into context (expensive in tokens), lost on compaction, and must be re-fetched on resume. There is no local, private system for document synthesis, cross-document reasoning, or citation tracking.

NotebookLM solves this but requires sending sensitive research data to Google. We need a local equivalent.

## Solution

A RAGFlow-based sidecar RAG system integrated into vamp via a custom MCP server, CLI commands, sidebar tab, and Claude Code skills.

**Key properties:**
- Project-scoped and opt-in (not every vamp project needs RAG)
- Persistent across sessions, reboots, and crashes
- Reduces token usage by retrieving relevant chunks instead of full documents
- Generates citation artifacts (BibTeX + annotated bibliography) on project close
- Fully local — no research data leaves the machine

## System Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     vamp session                         │
│                                                          │
│  ┌──────────────┐    ┌──────────────────┐               │
│  │  Claude Code  │◄──►│  Custom MCP       │              │
│  │  (left pane)  │    │  "vamp-rag"       │              │
│  └──────────────┘    └────────┬─────────┘               │
│                               │ REST API                 │
│  ┌──────────────┐    ┌────────▼─────────┐               │
│  │  Sidebar      │◄──┤  RAGFlow          │              │
│  │  (right pane) │    │  (Docker)         │              │
│  │  Tab 5: RAG   │    │  - Parsing        │              │
│  └──────┬───────┘    │  - Embedding      │              │
│         │            │  - Vector Store   │              │
│         ▼            │  - Retrieval      │              │
│  .vamp/rag.json      └──────────────────┘               │
└─────────────────────────────────────────────────────────┘
```

### Components

- **RAGFlow** — Docker containers running persistently. Handles document parsing (deepdoc), chunking, embedding, vector storage, and retrieval. Exposes REST API on localhost:9380.
- **vamp-rag MCP server** — Python process wrapping RAGFlow's REST API. Adds workflow intelligence: auto-ingestion, project lifecycle, bibliography generation. Runs as stdio MCP.
- **vamp CLI** — `vamp rag *` subcommands for human-initiated project management.
- **Sidebar RAG tab** — Reads `.vamp/rag.json`, displays project status, documents, queries.

### Data Flow

1. Claude does research → MCP auto-ingests documents into RAGFlow
2. Claude needs to reason → MCP queries RAGFlow → returns chunks with citations
3. User manages projects → `vamp rag` CLI → RAGFlow API + `.vamp/rag.json`
4. Sidebar polls `.vamp/rag.json` every 500ms for display

### State File Ownership

**`.vamp/rag.json` is written by `bin/vamp`'s background watcher**, consistent with how all other state files work (`state.json`, `files.json`, `metrics.json`, etc.). The watcher polls RAGFlow's REST API (health check + dataset stats) every 5 seconds and writes `rag.json` atomically. This keeps the sidebar's data source consistent — it always reads files written by the watcher, never by the MCP server.

The MCP server reads from `projects.json` and RAGFlow's API directly. It does not write `.vamp/rag.json`.

**`~/.config/vamp/ragflow/projects.json` is the canonical source of truth** for project metadata. Both the CLI and MCP server read/write this file. `.vamp/rag.json` is a projection regenerated each watcher cycle from `projects.json` + live RAGFlow API data. If they disagree, `projects.json` wins.

## RAGFlow Project Lifecycle

Projects map to RAGFlow "datasets." Naming convention: `vamp-{project-name}-{timestamp}`.

### States

```
    init ──► active ──► suspended ──► active (resume)
                │           │
                │           ▼
                │        frozen ────► active (thaw, default)
                │           │     └──► suspended (thaw --no-activate)
                │           │
                ▼           ▼
              close ◄──── close
                │
                ├──► archived (bibliography saved, dataset deleted, space freed)
                └──► deleted  (no artifact, fully removed)
```

| State | Containers | Dataset | Resume Time | Resource Cost |
|---|---|---|---|---|
| **active** | Running | In RAGFlow | Instant | Full (Docker + vectors) |
| **suspended** | Running | In RAGFlow | Instant | Full |
| **frozen** | Can be stopped | Exported to disk | Minutes (re-import) | Export file only (~30-50% of original) |
| **archived** | Can be stopped | Deleted | Full re-ingestion | Bibliography files only |

### Operations

| Command | What Happens |
|---|---|
| `vamp rag init` | Starts RAGFlow containers if not running. Creates dataset. Writes `.vamp/rag.json`. |
| `vamp rag resume <name>` | Reconnects to existing dataset. Writes `.vamp/rag.json`. |
| `vamp rag suspend` | Clears `.vamp/rag.json`. Dataset persists in RAGFlow. Containers keep running. |
| `vamp rag freeze <name>` | Exports dataset to disk. Deletes dataset from RAGFlow. Frees vector store space. |
| `vamp rag thaw <name>` | Re-imports frozen dataset into RAGFlow. Activates the project (writes `.vamp/rag.json`). Equivalent to thaw + resume in one step. Pass `--no-activate` to thaw without activating. |
| `vamp rag close` | Generates bibliography artifacts. Optionally deletes dataset. |
| `vamp rag delete <name>` | Deletes dataset and all documents. No artifact. |
| `vamp rag list` | Lists all datasets with status, doc count, size. |
| `vamp rag status` | Shows current active project, doc count, storage, container health. |

### Persistence

RAGFlow stores everything in Docker volumes (`restart: unless-stopped`). Survives reboots, crashes, and vamp session close.

**Project registry** at `~/.config/vamp/ragflow/projects.json`:

```json
{
  "schema_version": 1,
  "projects": [
    {
      "name": "protein-folding-review",
      "dataset_id": "abc123",
      "created_at": "2026-03-20T10:00:00Z",
      "last_active": "2026-03-20T14:30:00Z",
      "status": "suspended",
      "doc_count": 47,
      "size_mb": 312
    }
  ]
}
```

## Custom MCP Server — "vamp-rag"

### Tools

**Document Management:**

| Tool | Description |
|---|---|
| `rag_ingest` | Ingest a document (PDF, MD, TXT, CSV, XLSX) into active dataset. Accepts file path or URL. |
| `rag_ingest_text` | Ingest raw text with source label (web research results, API responses). |
| `rag_list_documents` | List all documents in active dataset with metadata. |
| `rag_delete_document` | Remove a specific document from the dataset. |
| `rag_update_metadata` | Update title, authors, year, DOI, journal for a document. Improves bibliography quality. |

**Retrieval:**

| Tool | Description |
|---|---|
| `rag_query` | Semantic search across dataset. Returns ranked chunks with source citations, page numbers, relevance scores. |
| `rag_query_document` | Query within a specific document only. |
| `rag_get_chunk` | Retrieve a specific chunk by ID (follow up on a citation). |

**Project Lifecycle:**

| Tool | Description |
|---|---|
| `rag_status` | Current project info — name, doc count, storage, health. |
| `rag_list_projects` | All projects across all states. |
| `rag_init_project` | Create a new RAG project. |
| `rag_resume_project` | Resume a suspended project. |
| `rag_suspend_project` | Suspend the active project. |
| `rag_freeze_project` | Freeze a project to disk. |
| `rag_thaw_project` | Thaw a frozen project. |
| `rag_close_project` | Generate bibliography and archive. |

**Bibliography:**

| Tool | Description |
|---|---|
| `rag_bibliography` | Generate annotated bibliography from current dataset. Returns BibTeX + markdown. |
| `rag_citation` | Get formatted citation for a specific document. |

### Response Format

Every retrieval response includes citation metadata:

```json
{
  "chunks": [
    {
      "content": "The protein folding rate was measured at...",
      "source": "smith2025-protein-dynamics.pdf",
      "page": 12,
      "section": "Results",
      "relevance": 0.94,
      "chunk_id": "chunk_abc123",
      "citation": {
        "bibtex_key": "smith2025protein",
        "formatted": "Smith et al. (2025), p. 12"
      }
    }
  ],
  "query": "protein folding rates",
  "total_results": 3
}
```

### MCP Registration

Always registered in `.claude/settings.local.json`. Returns graceful "no active project" responses when no project is active. No restarts needed.

The MCP server reads `RAGFLOW_API_KEY` from `$VAMP_RAG_CONFIG/.env` at startup — the key is not passed as an env var in the MCP config.

Note: `vamp rag setup` writes this config with fully expanded absolute paths (no `~`):

```json
{
  "mcpServers": {
    "vamp-rag": {
      "command": "/Users/dane/.local/share/vamp/vamp-rag-mcp/.venv/bin/python",
      "args": ["-m", "vamp_rag_mcp"],
      "env": {
        "RAGFLOW_API_URL": "http://localhost:9380",
        "VAMP_RAG_CONFIG": "/Users/dane/.config/vamp/ragflow"
      }
    }
  }
}
```

## Sidebar RAG Tab

Replaces `5:files`. Reads `.vamp/rag.json`.

### Layout (Active Project)

```
┌─────────────────────────┐
│  5:RAG                  │
│                         │
│  ▸ protein-folding      │
│    Status: active       │
│    Docs: 47  Size: 312M │
│                         │
│  DOCUMENTS ─────────────│
│  ● smith2025-protein.pdf│
│  ● chen2024-dynamics.pdf│
│  ◐ wang2026-review.pdf  │
│  ● notes/experiment-1.md│
│  ● data/results.csv     │
│                         │
│  RECENT QUERIES ────────│
│  "folding rates"    3 ↩ │
│  "binding affinity" 7 ↩ │
│  "methodology"      2 ↩ │
│                         │
│  PROJECTS ──────────────│
│  ▸ protein-folding  ●   │
│    drug-discovery   ◆   │
│    climate-models   ❄   │
│    genomics-2025    ▪   │
└─────────────────────────┘
```

### Layout (No Active Project)

```
┌─────────────────────────┐
│  5:RAG                  │
│                         │
│  No active RAG project  │
│                         │
│  Press 'R' to init      │
│  or `vamp rag init`     │
│                         │
│  PROJECTS ──────────────│
│    drug-discovery   ◆   │
│    climate-models   ❄   │
└─────────────────────────┘
```

### Status Icons

- `●` active
- `◆` suspended
- `❄` frozen
- `▪` archived
- `◐` parsing in progress

### Keybindings (RAG tab only)

All single-letter keys are tab-scoped — they only apply when the RAG tab is focused. The same key may have different meanings on other tabs (e.g., `r` is "restart" on Players, "resume" on RAG).

| Key | Action |
|---|---|
| `R` | Init new RAG project |
| `r` | Resume selected suspended project |
| `s` | Suspend active project |
| `d` | Delete selected document (requires confirmation: "Delete X? y/n") |
| `Enter` | Show document details |
| `↑/↓` | Navigate document/project list |

### State File: `.vamp/rag.json`

```json
{
  "schema_version": 1,
  "active_project": {
    "name": "protein-folding",
    "dataset_id": "abc123",
    "status": "active",
    "doc_count": 47,
    "size_mb": 312,
    "documents": [
      {
        "name": "smith2025-protein.pdf",
        "status": "parsed",
        "pages": 24,
        "chunks": 156,
        "ingested_at": "2026-03-20T10:15:00Z"
      }
    ],
    "recent_queries": [
      {
        "query": "folding rates",
        "results": 3,
        "timestamp": "2026-03-20T14:22:00Z"
      }
    ]
  },
  "projects": [
    { "name": "protein-folding", "status": "active", "doc_count": 47, "size_mb": 312 },
    { "name": "drug-discovery", "status": "suspended", "doc_count": 23, "size_mb": 180 },
    { "name": "climate-models", "status": "frozen", "doc_count": 112, "size_mb": 0 },
    { "name": "genomics-2025", "status": "archived", "doc_count": 0, "size_mb": 0 }
  ],
  "ragflow_healthy": true,
  "updated_at": "2026-03-20T14:30:00Z"
}
```

## Claude Code Skills

### Skill 1: `rag-research-ingest`

**Trigger:** When Claude performs research — downloads papers, web searches, reads user-provided documents.

**Behavior:**
- After retrieving useful content, call `rag_ingest` or `rag_ingest_text`
- Extract metadata when possible (title, authors, date, DOI)
- Skip if no RAG project is active
- Log what was ingested

### Skill 2: `rag-query`

**Trigger:** When Claude needs to reference previously ingested material — synthesis, writing, cross-document reasoning.

**Behavior:**
- Query RAG instead of re-reading full documents
- Include citations in responses (author, page, section)
- Use `rag_query_document` for single-document deep dives
- Use `rag_query` for cross-document reasoning
- Prefer RAG retrieval over re-fetching when content is already ingested

### Skill 3: `rag-manage`

**Trigger:** When user asks to manage RAG projects.

**Behavior:**
- Wraps lifecycle MCP tools with conversational guidance
- On close: generates bibliography, confirms before deleting
- On init: asks for project name, starts containers if needed
- On freeze: explains preservation and resume process

### Workflow Example

```
User: "Find papers on CRISPR delivery mechanisms"
  │
  ▼
Claude: uses research-lookup / web search / paper-search tools
  │
  ▼
rag-research-ingest skill: calls rag_ingest for each paper found
  │
  ▼
User: "Compare the delivery approaches across those papers"
  │
  ▼
rag-query skill: calls rag_query("delivery mechanisms comparison")
  │
  ▼
Claude: synthesizes from returned chunks, cites sources inline
```

## Bibliography Generation

Generated on `vamp rag close` or `rag_close_project`.

### BibTeX (`docs/research-bibliography.bib`)

```bibtex
@article{smith2025protein,
  title     = {Protein Folding Dynamics in Cellular Environments},
  author    = {Smith, J. and Chen, L. and Wang, R.},
  journal   = {Nature Structural Biology},
  year      = {2025},
  doi       = {10.1038/s41594-025-1234-5},
  note      = {Ingested 2026-03-20. 156 chunks, queried 12 times.}
}
```

### Annotated Markdown (`docs/research-bibliography.md`)

```markdown
# Research Bibliography: protein-folding

Project active: 2026-03-20 → 2026-04-15
Documents ingested: 47
Total queries: 234

## Sources

### Smith et al. (2025) — Protein Folding Dynamics in Cellular Environments
- **File:** smith2025-protein.pdf (24 pages, 156 chunks)
- **Queried:** 12 times
- **Top retrieved sections:** Results (8×), Discussion (3×), Methods (1×)
- **Key passages retrieved:**
  > "The folding rate was measured at 3.2 ± 0.4 μs⁻¹..." (p. 12)
  > "Crowding agents increased stability by 40%..." (p. 18)

## Query Log Summary
| Query | Count | Avg Results |
|-------|-------|-------------|
| "folding rates" | 15 | 4.2 |
| "binding affinity" | 12 | 6.1 |
```

Metadata extracted from PDF metadata fields, parsed content headers, reference sections, and user-provided parameters. Missing fields left empty, never hallucinated.

## Installation & Docker Setup

### Directory Structure

```
~/.config/vamp/ragflow/              ← RAGFlow infrastructure
├── docker-compose.yml
├── .env
├── projects.json                    ← Global project registry
└── frozen/
    └── {project-name}/

~/.local/share/vamp/vamp-rag-mcp/   ← MCP server
├── .venv/
├── pyproject.toml
└── src/vamp_rag_mcp/
    ├── __main__.py
    ├── server.py
    ├── ragflow_client.py
    ├── bibliography.py
    └── state.py

{project}/.vamp/rag.json             ← Per-session sidebar state
{project}/docs/research-bibliography.md
{project}/docs/research-bibliography.bib
```

### One-Time Setup: `vamp rag setup`

1. Pulls RAGFlow Docker images (~2GB slim)
2. Writes `docker-compose.yml` to `~/.config/vamp/ragflow/`
3. Generates RAGFlow API key
4. Starts containers
5. Installs vamp-rag MCP Python package into venv
6. Prints confirmation + next steps

### Container Management

| Command | Action |
|---|---|
| `vamp rag setup` | One-time install |
| `vamp rag up` | Start containers |
| `vamp rag down` | Stop containers (preserve volumes) |
| `vamp rag nuke` | Stop + delete all data (requires confirmation) |

Containers run with `restart: unless-stopped`.

## Changes to Existing Code

| File | Change |
|---|---|
| `bin/vamp` | Add `vamp rag` subcommand tree |
| `bin/vamp` | Replace files.json watcher updates with rag.json updates |
| `sidebar/src/app.rs` | Replace `Files` tab with `Rag`, add `RagState` |
| `sidebar/src/tabs/mod.rs` | Replace `files` module with `rag` |
| `sidebar/src/tabs/files.rs` | Delete |
| `sidebar/src/tabs/rag.rs` | New — renders RAG tab |
| `sidebar/src/state.rs` | Add `RagState` struct + JSON deserialization |

### Untouched

- All other sidebar tabs (players, charts, beads, setlist, metrics)
- Agent management code
- Beads integration
- Tmux session management
- install.sh (RAGFlow setup is via `vamp rag setup`)

## System Requirements

Validated against target machine:

| Resource | Required | Available |
|---|---|---|
| RAM | 16GB+ | 48GB (M4 Max) |
| Disk | 50GB | 253GB free |
| Docker | 24.0.0+ | 28.3.2 |
| Python | 3.10+ | 3.10.11 |
| Architecture | arm64 supported | arm64 |

## Error Handling & Degraded Mode

When RAGFlow containers are stopped or unhealthy:

- **MCP tools** return structured errors: `{"error": "ragflow_unavailable", "message": "RAGFlow is not running. Start with `vamp rag up`."}`
- **Sidebar** shows `RAGFlow: offline` in red where the project status normally appears. The `ragflow_healthy` field in `rag.json` is set by the watcher's health check (every 5 seconds). If the health check fails 3 consecutive times, `ragflow_healthy` flips to `false`.
- **Skills** detect the error response and inform the user, suggesting `vamp rag up` to restart.
- **No data loss** — Docker volumes persist even when containers are stopped.

### Ingestion Progress

Large documents (100+ page PDFs) take time to parse. Ingestion is asynchronous:
1. `rag_ingest` returns immediately with a document ID and `status: "parsing"`
2. The watcher polls RAGFlow for document status and updates `rag.json`
3. Sidebar shows `◐` for documents still parsing
4. Queries against a parsing document return partial results (already-parsed chunks)

### Metadata Correction

Many academic PDFs have poor metadata. The MCP exposes `rag_update_metadata` to manually correct title, authors, year, DOI, and journal for any document. This ensures bibliography quality even with poor source metadata.

## Concurrency

RAGFlow is a shared service. Multiple vamp sessions may interact with it simultaneously.

**Rules:**
- One active project per vamp session (enforced by `.vamp/rag.json` being per-project-directory)
- Multiple sessions can have different active projects simultaneously — RAGFlow handles concurrent dataset access
- `freeze` and `delete` check the lockfile directory (`~/.config/vamp/ragflow/locks/`) for an active lock on the dataset. If a valid (non-stale) lock is found, the operation is refused with: "Project is active in another session. Suspend it first."
- `vamp rag nuke` requires explicit `--confirm` flag and warns if any projects are active
- Concurrent `rag_ingest` calls to the same dataset are safe — RAGFlow handles this internally

**Lockfile:** When a project is activated, the watcher writes a lockfile at `~/.config/vamp/ragflow/locks/{dataset_id}.lock` containing the PID and project path. On suspend/close, the lockfile is removed. Stale lockfiles (PID no longer running) are cleaned up automatically.

## API Key Management

RAGFlow requires an API key for REST API access. The setup flow:

1. `vamp rag setup` starts RAGFlow containers
2. Waits for RAGFlow to become healthy (polls `/api/v1/system/status`, max 60s)
3. Uses RAGFlow's default admin credentials to authenticate via `/api/v1/user/login`
4. Creates an API key via the admin API
5. Writes the key to `~/.config/vamp/ragflow/.env` as `RAGFLOW_API_KEY=<key>`
6. The MCP server reads this env file at startup
7. The `.env` file is `chmod 600` (owner-read-only)

## Schema Versioning

Both `rag.json` and `projects.json` include a `schema_version` field:

```json
{
  "schema_version": 1,
  "projects": [...]
}
```

When the schema evolves, the watcher and MCP server perform automatic migration on read. Old schema versions are supported for at least one major vamp release.

## Frozen Dataset Format

`vamp rag freeze` exports datasets using RAGFlow's dataset export API. The export is stored as:

```
~/.config/vamp/ragflow/frozen/{project-name}/
├── manifest.json          ← Project metadata, schema version, export date
├── dataset_export.json    ← RAGFlow dataset export (documents + chunks + embeddings)
└── bibliography.md        ← Snapshot bibliography at freeze time
```

Frozen exports are portable between machines running the same RAGFlow version. The manifest records the RAGFlow version for compatibility checking on thaw.

## Open Questions

1. **Embedding model** — RAGFlow default vs. Ollama-hosted local model? RAGFlow's built-in embeddings work out of the box; Ollama would give more control but adds complexity.
2. **Chunk size tuning** — RAGFlow defaults are reasonable for papers. May need tuning for CSV/dataset files.

## Design Notes

- **Sidebar latency:** The watcher polls RAGFlow every 5s, sidebar polls `rag.json` every 500ms. This means sidebar data can be up to 5s stale after a RAGFlow state change (e.g., document finishes parsing). This is acceptable — the same latency exists for other tabs.
- **URL ingestion:** `rag_ingest` with a URL causes the MCP server to download the file to a temp directory, then upload to RAGFlow. RAGFlow does not fetch URLs natively. Network errors return a structured error to Claude.
- **Project naming:** Project names are validated to alphanumeric characters, hyphens, and underscores only. Max 64 characters. This prevents path traversal issues in the frozen directory structure.
