# RAG Sidecar Testing Plan — Design Spec

**Date:** 2026-03-20
**Status:** Draft

## Goal

Comprehensive testing of all RAGFlow sidecar functionality across three tiers: unit tests (mocked, CI-safe), live integration tests (real RAGFlow), and a manual checklist for full end-to-end verification including edge cases.

## Test Structure

| Tier | Runner | RAGFlow needed | When to run |
|---|---|---|---|
| **Unit** (existing + new) | pytest + cargo test + bats | No (mocked) | Every commit, CI |
| **Live integration** | pytest + bats with skip guards | Yes (running instance) | Before releases, after RAGFlow upgrades |
| **Manual checklist** | Human walkthrough | Yes | Before major releases, after significant changes |

## Test Fixtures

Located at `tests/fixtures/rag/`:

- `test-paper.pdf` — 1-2 page PDF with realistic research paper structure (title, abstract, headings, paragraphs, references). Generated or sourced from open-access content.
- `test-notes.md` — Markdown research notes with headings, inline citations, key findings, and cross-references.
- `test-data.csv` — Small tabular dataset (10-20 rows) with headers, numeric and text columns.

## Tier 1: Unit Test Gaps

New tests filling coverage gaps in the existing 176 tests.

### Python MCP Server (`rag/mcp/tests/test_server.py`)

11 untested handlers to cover:

1. `handle_rag_freeze_project` — verify status changes to "frozen" in registry
2. `handle_rag_thaw_project` — verify activates by default; with `no_activate=True` sets "suspended"
3. `handle_rag_close_project` — verify bibliography generation called, status set to "archived", active project cleared
4. `handle_rag_get_chunk` — verify chunk retrieval through mock, returns correct chunk data
5. `handle_rag_delete_document` — verify deletion call + health check enforced
6. `handle_rag_update_metadata` — verify fields updated via client call
7. `handle_rag_citation` — verify formatted citation returned with bibtex_key
8. `handle_rag_ingest_text` — verify text ingestion with source label
9. `handle_rag_list_documents` — verify document list returned from active dataset
10. `handle_rag_query_document` — verify scoped single-document query
11. `handle_rag_bibliography` — verify bibliography generation orchestration (distinct from testing the bibliography module directly)

### Python MCP Server — Lockfile & Concurrency (`rag/mcp/tests/test_state.py`)

Additional state tests:

1. `acquire_lock` then `is_locked` — verify lock held
2. `release_lock` then `is_locked` — verify lock released
3. Stale lock cleanup — write lockfile with dead PID, verify `is_locked` returns False and cleans up
4. Freeze refused when locked — mock a lock held by another PID, verify freeze returns error
5. Delete refused when locked — same pattern

### Python MCP Server — Error Response Consistency (`rag/mcp/tests/test_server.py`)

Verify all handlers that can fail return consistent `{"error": "...", "message": "..."}` format:

1. All document/retrieval handlers return `{"error": "no_active_project"}` when no project active
2. All RAGFlow-dependent handlers return `{"error": "ragflow_unavailable"}` when RAGFlow is down

### Sidebar Rust (`sidebar/src/tabs/rag.rs`)

Rendering edge cases:

1. Render with empty project list — no PROJECTS section shown
2. Render with RAGFlow offline (`ragflow_healthy: false`) — "RAGFlow: offline" in red
3. Render with document in "parsing" state — `◐` icon shown
4. Render with long project/document names — verify no panic, truncation works

### Bash CLI (`tests/integration/rag_test.bats`)

Additional unit-level tests added to the existing integration file (these don't require RAGFlow):

1. `rag_freeze` with non-existent project name — error message
2. `rag_thaw --no-activate` flag parsing — verify flag recognized
3. `rag_delete` with missing project — error message
4. Name validation rejects `../bad`, spaces, special characters
5. Name validation rejects names exceeding 64 characters
6. `rag_get_api_key` reads correctly from env file
7. `rag_down` without setup shows error
8. `rag_close` without active project shows error
9. `rag_resume` without project name shows error

## Tier 2: Live Integration Tests

### Skip Conditions

**Python:** `@pytest.mark.skipif(os.environ.get("RAGFLOW_LIVE") != "1", reason="Set RAGFLOW_LIVE=1 to run live tests")`

**Bash:** RAGFlow health check in `setup()`. Note: the datasets endpoint is authenticated, so this requires a valid API key in `~/.config/vamp/ragflow/.env`:
```bash
setup() {
    local api_key=$(grep '^RAGFLOW_API_KEY=' "$HOME/.config/vamp/ragflow/.env" 2>/dev/null | cut -d'=' -f2-)
    if ! curl -sf http://localhost:9380/api/v1/datasets -H "Authorization: Bearer $api_key" > /dev/null 2>&1; then
        skip "RAGFlow not running or API key not configured"
    fi
}
```

### Python Live Tests (`rag/mcp/tests/test_live_integration.py`)

Sequential tests (each builds on prior state):

1. **Health check** — `is_healthy()` returns True
2. **Create dataset** — create `vamp-test-{timestamp}`, verify ID returned
3. **Upload PDF** — ingest `tests/fixtures/rag/test-paper.pdf`, verify document ID
4. **Upload markdown** — ingest `test-notes.md`, verify document ID
5. **Upload CSV** — ingest `test-data.csv`, verify document ID
6. **Ingest text** — ingest raw text with source label, verify document ID
7. **Wait for parsing** — poll `list_documents` until all status = "COMPLETED" (timeout 120s, poll every 5s)
8. **List documents** — verify 4 documents in dataset
9. **Query** — semantic search, verify chunks returned with relevance scores > 0
10. **Query document** — query within specific document, verify scoped results
11. **Update metadata** — set title/authors on uploaded PDF, verify change persists via `list_documents`
12. **Get chunk** — retrieve specific chunk by ID from query results, verify content matches
13. **Ingest from URL** — ingest a document via URL (e.g., a small open-access PDF), verify document ID returned
14. **Delete document** — remove one document, verify count drops
15. **Cleanup** — delete test dataset, verify `list_datasets` no longer contains it

### Bash Live Tests (`tests/integration/rag_live_test.bats`)

Full project lifecycle:

1. **`vamp rag init test-live`** — verify in `projects.json`, `.vamp/rag-active` written
2. **`vamp rag status`** — shows "test-live" and "healthy"
3. **`vamp rag list`** — shows project with `●` active icon
4. **`vamp rag suspend`** — `.vamp/rag-active` removed, status "suspended" in registry
5. **`vamp rag resume test-live`** — `.vamp/rag-active` restored, status "active"
6. **`vamp rag freeze test-live`** — status "frozen", manifest exists in frozen dir
7. **`vamp rag thaw test-live`** — status back to "active", `.vamp/rag-active` written
8. **`vamp rag close`** — bibliography files generated in `docs/`, status "archived"
9. **`vamp rag delete test-live`** — removed from registry

### Running Live Tests

```bash
# Ensure RAGFlow is running
vamp rag up
# Wait for healthy (may take 1-2 minutes on first start)

# Python live tests
cd rag/mcp && source .venv/bin/activate
RAGFLOW_LIVE=1 pytest tests/test_live_integration.py -v --timeout=300

# Bash live tests
./tests/run_tests.sh tests/integration/rag_live_test.bats
```

## Tier 3: Manual Checklist

### Part A: Setup & Init
- [ ] Run `vamp rag setup` from scratch (or verify already set up)
- [ ] Verify Docker containers are running: `docker ps | grep ragflow`
- [ ] Verify MCP config is printed and can be added to settings
- [ ] Start a vamp session: `vamp`
- [ ] Verify sidebar tab 5 shows "RAG" with "No active RAG project"
- [ ] Run `vamp rag init test-project`
- [ ] Verify sidebar updates within 5 seconds to show active project

### Part B: Document Ingestion
- [ ] Ingest a PDF via MCP: ask Claude to `rag_ingest` the test fixture
- [ ] Ingest a markdown file
- [ ] Ingest a CSV
- [ ] Ingest raw text via `rag_ingest_text`
- [ ] Verify sidebar DOCUMENTS section shows all 4 with `●` parsed status
- [ ] Verify sidebar doc count and size update

### Part C: Retrieval & Citations
- [ ] Query across all documents via `rag_query`
- [ ] Verify chunks returned with relevance scores
- [ ] Verify citation metadata present (source, page, bibtex_key)
- [ ] Query within a single document via `rag_query_document`
- [ ] Verify results are scoped to that document
- [ ] Verify sidebar RECENT QUERIES section updates
- [ ] Retrieve a specific chunk via `rag_get_chunk`

### Part D: Project Lifecycle
- [ ] Run `vamp rag suspend` — sidebar shows "No active RAG project", PROJECTS shows `◆`
- [ ] Run `vamp rag resume test-project` — sidebar restores active state
- [ ] Run `vamp rag freeze test-project` — PROJECTS shows `❄`
- [ ] Run `vamp rag thaw test-project` — project reactivates
- [ ] Run `vamp rag list` — formatted output with correct icons

### Part E: Close & Bibliography
- [ ] Run `vamp rag close`
- [ ] Verify `docs/research-bibliography.bib` exists and contains `@article` or `@misc` entries: `grep -c '@' docs/research-bibliography.bib`
- [ ] Verify `docs/research-bibliography.md` exists with annotated entries, query log, and non-zero document count
- [ ] Verify project status is "archived" (`▪` in sidebar)

### Part F: Edge Cases
- [ ] Stop RAGFlow: `vamp rag down`
- [ ] Verify sidebar shows "RAGFlow: offline" in red
- [ ] Run `vamp rag status` — shows "offline"
- [ ] Try `rag_query` via MCP — graceful error mentioning `vamp rag up`
- [ ] Restart RAGFlow: `vamp rag up`
- [ ] Verify sidebar recovers to healthy within 10 seconds
- [ ] Test invalid project name: `vamp rag init "../bad-name"` — rejection
- [ ] Test `vamp rag nuke` without `--confirm` — safety message
- [ ] Test `vamp rag delete` on non-existent project — error message
- [ ] Test `vamp rag init` with name exceeding 64 characters — rejection
- [ ] Ingest a document via URL — verify it appears in sidebar

### Part F2: Concurrent Session Safety
- [ ] Open two terminal windows, both in the same vamp project directory
- [ ] In terminal 1: `vamp rag init concurrent-test` — verify success
- [ ] In terminal 2: `vamp rag freeze concurrent-test` — verify refusal ("Project is active in another session")
- [ ] In terminal 1: `vamp rag suspend` — verify success
- [ ] In terminal 2: `vamp rag freeze concurrent-test` — should now succeed

### Part F3: Sidebar Keybindings
- [ ] Navigate to RAG tab (press `5`)
- [ ] Press `R` — verify RAG init command is sent (check activity log)
- [ ] Press `s` — verify suspend command is sent
- [ ] Press `r` — verify resume command is sent
- [ ] Use `↑/↓` to navigate document/project list (if items present)

### Part G: Cleanup
- [ ] Run `vamp rag delete test-project` (if not already archived/deleted)
- [ ] Verify `vamp rag list` shows no projects (or only archived)
- [ ] Optionally `vamp rag down` to free resources

## New Files

| File | Purpose |
|---|---|
| `tests/fixtures/rag/test-paper.pdf` | Test fixture: small research paper |
| `tests/fixtures/rag/test-notes.md` | Test fixture: markdown research notes |
| `tests/fixtures/rag/test-data.csv` | Test fixture: small tabular dataset |
| `rag/mcp/tests/test_live_integration.py` | Live Python integration tests |
| `tests/integration/rag_live_test.bats` | Live bash integration tests |

## Modified Files

| File | Change |
|---|---|
| `rag/mcp/tests/test_server.py` | Add 11 handler tests + 2 error consistency tests |
| `rag/mcp/tests/test_state.py` | Add 5 lockfile/concurrency tests |
| `sidebar/src/tabs/rag.rs` | Add 4 rendering edge case tests |
| `tests/integration/rag_test.bats` | Add 9 CLI unit tests (no RAGFlow needed) |

## Success Criteria

All three tiers pass:
1. Unit tests: all existing + new tests green
2. Live integration: full round-trip (create → ingest → query → lifecycle → bibliography → cleanup)
3. Manual checklist: all boxes checked including edge cases (RAGFlow down/recovery, invalid input, concurrent safety, sidebar real-time updates)
