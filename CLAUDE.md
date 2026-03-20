# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Note:** When adding or changing features, always update both this file and README.md to keep documentation in sync.

## Project Overview

Vamp is a terminal-native development environment for Claude Code. It creates a 2-panel tmux workspace: Claude Code (left) + a Ratatui sidebar (right) that manages multiple agents across 6 tabs with a Catppuccin Macchiato theme.

## Commands

```bash
# Install
./install.sh

# Run vamp (starts tmux session)
vamp                    # Current directory
vamp ~/Projects/app     # Specific directory

# Session management
vamp list               # List active sessions
vamp attach <name>      # Attach to session
vamp kill <name>        # Kill session
vamp killall            # Kill all sessions

# Project initialization
vamp init               # Creates .git, beads, CLAUDE.md template

# Multi-agent mode
vamp agent add <type>   # Add agent (claude, codex, cursor)
vamp agent list         # List all agents and status
vamp agent kill <id>    # Kill an agent
vamp agent merge        # Merge agent branches to main

# Self-update
vamp update             # Update to latest GitHub release
vamp update --check     # Check for updates without installing

# Diagnostics
vamp doctor             # Check setup and show recommendations
```

## Testing

Run tests using bats-core:

```bash
# Run all tests
./tests/run_tests.sh

# Run specific category
./tests/run_tests.sh unit
./tests/run_tests.sh integration

# Run specific file
./tests/run_tests.sh tests/unit/args_test.bats
```

Test files are in `tests/unit/` and `tests/integration/`. CI runs automatically via GitHub Actions.

## Architecture

```
bin/vamp (bash)                          sidebar/ (Rust/Ratatui)
├── creates tmux session                 ├── runs in right tmux pane
├── agent lifecycle (create/kill)        ├── reads .vamp/state.json
├── worktree management                  ├── writes .vamp/commands.json
├── state file writer                    ├── renders 6 tabs
└── command watcher (bg loop)            └── keyboard controls
```

**bin/vamp** - Main entry point. Bash script that:
- Parses subcommands (list, attach, kill, init, agent, help)
- Creates tmux sessions with a 2-pane layout: Claude Code (left) + sidebar (right)
- Manages agent lifecycle: create/kill agents with git worktree isolation
- Writes `.vamp/state.json` for sidebar to read
- Runs background command watcher that processes sidebar commands

**sidebar/** - Rust/Ratatui sidebar application:
- 6 tabs: players (agents), charts (git/files), beads (issues), setlist (activity), rag (research), metrics (system/claude)
- Catppuccin Macchiato theme
- Reads `.vamp/state.json` for agent data (polls mtime every 500ms)
- Writes `.vamp/commands.json` for agent control
- Keyboard: Tab/Shift-Tab cycles tabs, 1-6 direct select, A/X/f/p/r/R agent controls

**Tmux Layout:**
```
+---------------------------+------------------+
|                           |   vamp-sidebar   |
|      Claude Code          |   (Ratatui)      |
|      (main agent)         |   6 tabs:        |
|                           |   players/charts |
|                           |   beads/setlist  |
|                           |   rag/metrics    |
+---------------------------+------------------+
Left: 75%                   Right: 25%
```
Additional agents get their own tmux windows, each with a worktree.

**Communication:**
- `bin/vamp` writes `.vamp/state.json` → sidebar reads it
- Sidebar writes `.vamp/commands.json` → bash command watcher reads it
- Both use atomic writes (temp file + rename) to prevent races

**lib/vamp-utils.sh** - Shell aliases and functions sourced in user's shell:
- Launcher shortcuts: `v`, `vp`, `va`, `vk`, `vl`, `vin`
- Agent shortcuts: `vag`, `vaa`, `val`, `vak`, `vam`
- Beads shortcuts: `bds`, `bdl`, `bdn`, `bdp`, `bdcp`, `bdd`
- Claude shortcuts: `ccr`, `ccc`, `ccs`, `cco`
- Workflow helpers: `standup`, `eod`

**install.sh** - Installer that:
- Installs dependencies via brew/apt/dnf/pacman
- Copies files to `~/.local/bin` and `~/.local/share/vamp`
- Builds and installs sidebar binary (requires Rust/cargo)
- Creates config at `~/.config/vamp/config`
- Adds PATH and source lines to shell rc file

## Configuration

User config lives at `~/.config/vamp/config`:
- `VAMP_CLAUDE_CMD` - claude command
- `VAMP_CLAUDE_FLAGS` - flags passed to all Claude instances (default: `--dangerously-skip-permissions`)
- `VAMP_AGENT_CLAUDE_CMD` / `VAMP_AGENT_CODEX_CMD` / `VAMP_AGENT_CURSOR_CMD` - per-type agent commands
- `VAMP_PROJECTS_DIR` - for project picker

By default, all Claude Code instances launched by vamp use `--dangerously-skip-permissions`. To disable this, set `VAMP_CLAUDE_FLAGS=""` in your config.

## Beads Integration

Vamp integrates with [beads](https://github.com/steveyegge/beads) for AI-native task tracking that maintains context across Claude Code sessions.

### Setup

```bash
# Global setup (installs Claude Code hooks)
vamp setup

# Per-project setup (during vamp init)
vamp init              # Initializes git, beads, git hooks, CLAUDE.md
```

The `vamp setup` command installs:
- **SessionStart hook** - runs `bd prime` when Claude Code starts
- **PreCompact hook** - runs `bd prime` before context compaction
- **Git hooks** - auto-sync beads with commits

### Auto-Approval

To avoid prompts for beads commands, add to `.claude/settings.local.json`:
```json
{
  "permissions": {
    "allow": ["Bash(bd:*)"]
  }
}
```

### Workflow

**Session Start:**
```bash
ss                     # Primes beads context, shows ready tasks, git status
# Or manually:
bd prime               # Load beads context into Claude
bd ready               # See available work
```

**During Session:**
```bash
bds                    # Show ready tasks
bdip                   # Show in-progress tasks
bdcp <id> <notes>      # Checkpoint progress
bdn "Task title"       # Create new task
bdd <id>               # Close task
```

**Session End:**
```bash
se                     # Syncs beads, shows status
# Or manually:
bd sync                # Sync beads with git
eod                    # End-of-day checkpoint prompt
```

### Shell Aliases

| Alias | Command | Description |
|-------|---------|-------------|
| `bds` | `bd ready` | Ready tasks |
| `bdl` | `bd list` | All tasks |
| `bda` | `bd list --all` | Including closed |
| `bdip` | `bd list --status in_progress` | In progress |
| `bdb` | `bd list --status blocked` | Blocked |
| `bdn` | `bd create ... -t task` | New task |
| `bdp` | `bd create ... --priority 0` | New P0 task |
| `bdcp` | `bd update + bd show` | Checkpoint |
| `bdd` | `bd close` | Close task |
| `bdpr` | `bd prime` | Prime context |
| `bdsy` | `bd sync` | Sync with git |
| `bdco` | `bd compact --stats` | Compact (memory decay) |
| `ss` | `session_start` | Start workflow |
| `se` | `session_end` | End workflow |

## Multi-Agent Mode

Multi-agent mode enables running multiple AI coding agents (Claude, Codex, Cursor) in parallel, each with git worktree isolation managed by the sidebar.

### Architecture

**Agent Types:**
- `claude` (BRASS) - Claude Code CLI
- `codex` (KEYS) - Codex CLI
- `cursor` (STRINGS) - Cursor CLI

**Git Worktrees:**
- Each agent gets its own directory: `.vamp-agents/<name>/`
- Each directory is a git worktree with its own branch: `agent/<name>`
- The main agent works directly in the project directory (no worktree)
- Changes are isolated until explicitly merged

**Sidebar Tabs:**
- **1:players** - Agent list grouped by type, controls (add/kill/pause/focus/restart)
- **2:charts** - Git branches, remotes, worktrees, file changes with conflict detection
- **3:beads** - Issue tracker (reads from beads via `bd list`)
- **4:setlist** - Activity log of agent events
- **5:rag** - RAG project status, document list, ingestion activity
- **6:metrics** - System load, memory, Claude usage stats, agent health

### Workflow

**Adding agents:**
```bash
vamp agent add claude       # Add a Claude agent
vamp agent add codex        # Add a Codex agent
# Or press 'A' in the sidebar Players tab
```

**Monitoring:**
```bash
vamp agent list             # Show all agents
# Or use the sidebar tabs for real-time status
```

**Merging work:**
```bash
vamp agent merge            # Merge agent branches to main
vamp agent kill <id> --remove  # Kill and clean up agent
```

### Agent Shell Aliases

| Alias | Command | Description |
|-------|---------|-------------|
| `vag` | `vamp agent` | Agent commands |
| `vaa` | `vamp agent add claude` | Add Claude agent |
| `val` | `vamp agent list` | List agents |
| `vak` | `vamp agent kill` | Kill agent |
| `vam` | `vamp agent merge --all` | Merge all |

## RAG Integration

Vamp integrates with [RAGFlow](https://github.com/infiniflow/ragflow) for retrieval-augmented generation, enabling persistent research memory across sessions. Documents, papers, and web content are chunked, embedded, and stored so Claude can query previously ingested material rather than re-reading full documents.

### Setup

```bash
# First-time RAGFlow installation (Docker required)
vamp rag setup

# Initialize a RAG project for your current research
vamp rag init myproject
```

`vamp rag setup` will:
- Start RAGFlow via Docker Compose
- Set up a Python venv and install the MCP server package
- Print the MCP config to add to `.claude/settings.local.json`

### Workflow

**Starting a research session:**
```bash
vamp rag status         # Check active project and RAGFlow health
vamp rag init <name>    # Create and activate a new research project
vamp rag resume <name>  # Resume a previously suspended project
```

**During research:**
- Claude auto-ingests papers and web content when RAG skills are enabled
- Query via MCP tools (`rag_query`, `rag_query_document`)
- Monitor ingestion in the sidebar **5:rag** tab

**Ending a research session:**
```bash
vamp rag suspend        # Pause project (keeps dataset, frees focus)
vamp rag freeze <name>  # Snapshot metadata and free RAGFlow resources
vamp rag close          # Archive project, generate bibliography
```

### Command Reference

| Command | Description |
|---------|-------------|
| `vamp rag setup` | First-time RAGFlow installation (Docker, venv, config) |
| `vamp rag init <name>` | Initialize RAG project with dataset |
| `vamp rag resume <name>` | Resume a suspended or frozen project |
| `vamp rag suspend` | Suspend the active project |
| `vamp rag freeze <name>` | Freeze project (snapshot metadata, free resources) |
| `vamp rag thaw <name>` | Thaw a frozen project |
| `vamp rag close` | Archive and generate bibliography |
| `vamp rag delete <name>` | Delete project and dataset |
| `vamp rag list` | List all RAG projects |
| `vamp rag status` | Show active project and RAGFlow health |
| `vamp rag up` | Start RAGFlow containers |
| `vamp rag down` | Stop RAGFlow containers |
| `vamp rag help` | Show all RAG commands |

### Skills

RAG skills in `rag/skills/` guide Claude's behavior automatically:
- **rag-research-ingest** - Auto-ingests papers/web content after retrieval
- **rag-query** - Queries RAG instead of re-reading ingested documents
- **rag-manage** - Handles project lifecycle commands from natural language

### Lifecycle

```
setup → init → [suspend/resume] → [freeze/thaw] → close → delete
```

## Tmux Session Settings

Vamp configures each tmux session with:
- `mouse on` - enables mouse scrolling, pane selection, border dragging
- `focus-events on` - better iTerm2 integration
- Status bar showing `vamp v{VERSION} | HH:MM`

**iTerm2 Requirement:** For mouse support, enable "Mouse reporting" in iTerm2 → Preferences → Profiles → Terminal.

## Versioning

Version is defined in `bin/vamp` as `VAMP_VERSION`. Follow semantic versioning:
- **MAJOR** (x.0.0) - Breaking changes
- **MINOR** (0.x.0) - New features, backward compatible
- **PATCH** (0.0.x) - Bug fixes, backward compatible

Increment the version when adding features or fixes. The version displays in the tmux status bar.

## Dependencies

Required: tmux, Claude Code CLI, Rust/cargo (for building sidebar)
Recommended: jq, fzf, beads, bv (beads_viewer)
