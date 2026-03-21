# RAG Sidecar Testing Checklist

## Prerequisites

```bash
# 1. Reinstall vamp (your installed copy doesn't have rag commands yet)
cd ~/Documents/GitHub/vamp
./install.sh

# 2. Kill any accidental "vamp-rag" session from the old binary
vamp kill rag 2>/dev/null

# 3. Verify rag subcommand works
vamp rag help
```

---

## Unit Tests (No RAGFlow needed)

```bash
cd ~/Documents/GitHub/vamp
```

- [ ] **Python tests**
```bash
cd rag/mcp && source .venv/bin/activate && pytest tests/ -v --ignore=tests/test_live_integration.py
```
Expected: 146 passed

- [ ] **Sidebar tests**
```bash
cd sidebar && cargo test
```
Expected: 70 passed

- [ ] **Bash tests**
```bash
./tests/run_tests.sh tests/integration/rag_test.bats
```
Expected: 23 passed

---

## Setup RAGFlow

- [ ] **Run setup**
```bash
vamp rag setup
```
This pulls Docker images (~2GB), starts containers, and generates an API key. Takes 2-5 minutes.

- [ ] **Verify containers are running**
```bash
docker ps | grep ragflow
```
Should show 5 containers: ragflow-server, ragflow-es, ragflow-mysql, ragflow-minio, ragflow-redis

- [ ] **Add MCP config** — copy the JSON printed by setup into `.claude/settings.local.json` under `mcpServers`

---

## Live Integration Tests (RAGFlow must be running)

- [ ] **Python live tests**
```bash
cd rag/mcp && source .venv/bin/activate
RAGFLOW_LIVE=1 pytest tests/test_live_integration.py -v --timeout=300
```
Expected: 17 passed (parsing step may take up to 2 minutes)

- [ ] **Bash live tests**
```bash
./tests/run_tests.sh tests/integration/rag_live_test.bats
```
Expected: 9 passed

---

## Manual Testing

### A: Init & Sidebar
- [ ] Start a vamp session: `vamp`
- [ ] Verify sidebar tab 5 shows "RAG" with "No active RAG project"
- [ ] Run `vamp rag init test-project`
- [ ] Verify sidebar updates to show active project within 5s
- [ ] Run `vamp rag status` — should show "test-project" + "healthy"

### B: Document Ingestion (via Claude MCP)
Start a new Claude session in the vamp pane, then ask Claude to:
- [ ] `rag_ingest` with `tests/fixtures/rag/test-paper.pdf`
- [ ] `rag_ingest` with `tests/fixtures/rag/test-notes.md`
- [ ] `rag_ingest` with `tests/fixtures/rag/test-data.csv`
- [ ] `rag_ingest_text` with some text and a source label
- [ ] Check sidebar — DOCUMENTS section should show 4 items with `●` parsed

### C: Retrieval & Citations
Ask Claude to:
- [ ] `rag_query` — "protein folding rate" — verify chunks returned with relevance scores
- [ ] `rag_query_document` — query within a specific document
- [ ] `rag_get_chunk` — retrieve a specific chunk by ID
- [ ] Verify sidebar RECENT QUERIES section updates

### D: Project Lifecycle
- [ ] `vamp rag suspend` — sidebar shows "No active RAG project", list shows `◆`
- [ ] `vamp rag resume test-project` — sidebar restores active state
- [ ] `vamp rag freeze test-project` — list shows `❄`
- [ ] `vamp rag thaw test-project` — project reactivates
- [ ] `vamp rag list` — verify formatted output

### E: Close & Bibliography
- [ ] `vamp rag close` — generates bibliography
- [ ] Verify `docs/research-bibliography.bib` exists with `@article` or `@misc` entries
- [ ] Verify `docs/research-bibliography.md` exists with annotated entries
- [ ] Verify project shows as archived (`▪`)

### F: Edge Cases
- [ ] `vamp rag down` — sidebar shows "RAGFlow: offline" in red
- [ ] `vamp rag status` — shows "offline"
- [ ] Ask Claude to `rag_query` — should get graceful error about `vamp rag up`
- [ ] `vamp rag up` — sidebar recovers within 10s
- [ ] `vamp rag init "../bad-name"` — should be rejected
- [ ] `vamp rag nuke` (without --confirm) — safety message
- [ ] `vamp rag delete` on non-existent project — error

### G: Cleanup
- [ ] `vamp rag delete test-project` (if needed)
- [ ] `vamp rag list` — empty or archived only
- [ ] `vamp rag down` (optional, frees ~27GB RAM)

---

## Quick Reference

| Command | What it does |
|---------|-------------|
| `vamp rag setup` | One-time Docker + MCP install |
| `vamp rag up` / `down` | Start/stop RAGFlow containers |
| `vamp rag init <name>` | Create RAG project |
| `vamp rag suspend` / `resume <name>` | Pause/unpause project |
| `vamp rag freeze <name>` / `thaw <name>` | Deep freeze/restore |
| `vamp rag close` | Archive + generate bibliography |
| `vamp rag list` / `status` | View projects/current state |
| `vamp rag delete <name>` | Remove project |
| `vamp rag nuke --confirm` | Delete ALL RAGFlow data |
