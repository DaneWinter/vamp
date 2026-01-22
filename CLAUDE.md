# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Note:** When adding or changing features, always update both this file and README.md to keep documentation in sync.

## Project Overview

Vamp is a terminal-native development environment for Claude Code. It creates a tmux-based workspace with integrated file browsing (yazi), system monitoring (htop), beads issue viewer, and optional beads task tracking.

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

# Remote SSH (work on remote machines)
vamp ssh <target>       # Start remote session
vamp remotes            # List configured remotes
vamp remotes add        # Add a new remote
vamp remote-install     # Install vamp on remote
vamp list --remote      # List remote sessions

# Swarm mode (parallel Claude instances)
vamp swarm              # Start with 4 workers (default)
vamp swarm -w 2         # Start with N workers (1-8)
vamp swarm --status     # Show worker status and changes
vamp swarm --merge      # Merge swarm branches to main
vamp swarm --cleanup    # Remove worktrees (keep branches)
vamp swarm --finish     # Merge + cleanup + delete branches
```

No build or test commands - this is a bash-only project.

## Architecture

**bin/vamp** - Main entry point. A single bash script (~400 lines) that:
- Parses subcommands (list, attach, kill, init, help)
- Creates tmux sessions with a 5-pane layout: Claude Code, shell, file viewer, htop, usage checker
- The shell pane runs `bd ready` on startup if beads is detected, then is available for any commands
- Adds one additional tmux window: beads viewer
- Includes a usage checker pane (Claude instance) for running `/usage` to check session limits

**Tmux Windows:**
- Window 0 "main": 5-pane layout with Claude Code, shell, yazi, htop, and usage checker
- Window 1 "beads": beads issue viewer (`bv` if installed, simple dashboard fallback)
- Window 2 "swarm": grid of Claude instances (when swarm mode active)

**Main Window Panes:**
- Pane 0: Claude Code (top left, 75%) - main work area
- Pane 1: Shell (bottom left, 25%) - runs `bd ready` on startup if beads detected
- Pane 2: File viewer/yazi (top right)
- Pane 3: htop (middle right)
- Pane 4: Usage checker (bottom right) - Claude instance for running `/usage` to check session limits

**lib/vamp-utils.sh** - Shell aliases and functions sourced in user's shell:
- Launcher shortcuts: `v`, `vp`, `va`, `vk`, `vl`, `vi`
- Remote shortcuts: `vr`, `vrl`, `vrm`, `vrt`
- Beads shortcuts: `bds`, `bdl`, `bdn`, `bdp`, `bdcp`, `bdd`
- Claude shortcuts: `ccr`, `ccc`, `ccs`, `cco`
- Workflow helpers: `standup`, `eod`

**lib/vamp-ssh.sh** - SSH helper functions for remote sessions:
- Remote host configuration parsing
- SSH connection management
- Remote command execution
- Tmux session management over SSH

**install.sh** - Installer that:
- Installs dependencies via brew/apt/dnf/pacman
- Copies files to `~/.local/bin` and `~/.local/share/vamp`
- Creates config at `~/.config/vamp/config`
- Adds PATH and source lines to shell rc file

## Configuration

User config lives at `~/.config/vamp/config`:
- `VAMP_FILE_VIEWER` - yazi, lf, ranger, nnn
- `VAMP_MONITOR` - htop, btop, glances
- `VAMP_CLAUDE_CMD` - claude command
- `VAMP_PROJECTS_DIR` - for project picker
- `VAMP_SSH_MODE` - ssh, mosh, autossh
- `VAMP_SSH_TIMEOUT` - connection timeout in seconds

Remote hosts are configured in `~/.config/vamp/remotes.conf` (see Remote SSH section).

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

### Usage Checker Pane

The bottom-right pane contains a Claude instance dedicated to checking session limits. Run `/usage` in this pane to see:

- Current session context usage (how close to compaction)
- Token counts and model info
- Cost estimates

This helps you know when you're approaching session limits before context compaction occurs.

## Swarm Mode

Swarm mode enables running multiple Claude Code instances in parallel, each working on separate tasks with git worktree isolation.

### Architecture

**Git Worktrees:**
- Each worker gets its own directory: `.vamp-workers/worker-1`, `.vamp-workers/worker-2`, etc.
- Each directory is a git worktree with its own branch: `swarm/worker-1`, `swarm/worker-2`, etc.
- Changes are isolated until explicitly merged back to main

**Tmux Layout:**
- Swarm creates a new window (Window 2) with a grid of panes
- Grid adapts to worker count: 2 workers = 2x1, 4 workers = 2x2, 6 workers = 3x2, etc.
- Each pane runs an independent Claude Code instance

**Beads Coordination:**
- Workers share the same beads database via git sync
- Each worker claims issues with `bd update <id> --status=in_progress`
- Prevents duplicate work across workers

**Worker Isolation:**
- Each worker receives a context prompt with explicit workspace boundaries
- A `.vamp-worker` file is created in each worktree with isolation metadata
- Workers are instructed to ONLY edit files within their worktree path
- The main project directory is explicitly marked as forbidden
- Workers can run `pwd` or `cat .vamp-worker` to verify their workspace

### Swarm Workflow

**Starting a swarm:**
```bash
cd ~/Projects/my-app
bd ready                    # Check available work
vamp swarm -w 3             # Start 3 parallel workers
```

**Worker initialization:**
- Each worker starts in its worktree directory
- Runs `bd ready` to show available issues
- Starts Claude Code ready to work

**During work:**
```bash
# In each worker pane:
bd update <id> --status=in_progress  # Claim an issue
# ... Claude works on the task ...
git add . && git commit -m "..."      # Commit to worker branch
bd close <id>                          # Mark complete
```

**Monitoring progress:**
```bash
vamp swarm --status         # Shows each worker's branch and commits
```

**Finishing:**
```bash
vamp swarm --merge          # Merge all branches to main (interactive)
vamp swarm --cleanup        # Remove worktrees, keep branches
vamp swarm --finish         # Full cleanup: merge + cleanup + delete branches
```

### Swarm Shell Aliases

| Alias | Command | Description |
|-------|---------|-------------|
| `vs` | `vamp swarm` | Start swarm (4 workers) |
| `vss` | `vamp swarm --status` | Check swarm status |
| `vsf` | `vamp swarm --finish` | Finish and cleanup |

### Conflict Resolution

If a merge fails due to conflicts:
1. Resolve conflicts manually in the main worktree
2. Run `git commit` to complete the merge
3. Continue with remaining branches

Workers modifying the same files will create merge conflicts. Best practices:
- Assign workers to different areas of the codebase
- Use beads to coordinate work assignment
- Commit frequently with small changes

## Remote SSH

Vamp supports running development environments on remote machines via SSH. This is useful for:
- Model training on GPU servers
- Data science work on compute clusters
- Development on cloud instances

### Quick Start

```bash
# Configure a remote host
vamp remotes add ml-server

# Start a remote session
vamp ssh ml-server              # Uses default project path
vamp ssh ml-server:~/myproject  # Specific project path
vamp ssh user@host:/path        # Direct SSH (no config needed)

# List remote sessions
vamp list --remote

# Attach to a remote session
vamp attach myproject --host ml-server
```

### Remote Configuration

Remote hosts are configured in `~/.config/vamp/remotes.conf`:

```ini
[ml-server]
host = ubuntu@192.168.1.100
port = 22
key = ~/.ssh/ml_key
project_dir = ~/workspace

[gpu-box]
host = dane@gpu.example.com
project_dir = ~/projects
```

### Managing Remotes

```bash
vamp remotes              # List configured remotes
vamp remotes add <name>   # Add a new remote interactively
vamp remotes remove <n>   # Remove a remote
vamp remotes test [name]  # Test connectivity
```

### Installing Vamp on Remote

```bash
# Install vamp and dependencies on remote machine
vamp remote-install ml-server

# Check what's missing without installing
vamp remote-install ml-server --check
```

The remote-install command will:
1. Detect the remote OS and package manager
2. Install tmux, htop, fzf, jq if missing
3. Copy vamp scripts to `~/.local/bin`
4. Configure shell integration

**Note:** Claude Code CLI must be installed manually on the remote machine.

### How It Works

When you run `vamp ssh`:
1. SSH connection is established
2. If the project has beads, it syncs with git
3. Vamp starts on the remote machine
4. Tmux session runs on remote
5. When you detach, beads syncs again
6. Remote session persists (reconnect with `vamp attach --host`)

### Remote Swarm Mode

Swarm mode works on remote machines:

```bash
vamp swarm --host ml-server -w 8   # 8 workers on remote GPU box
vamp swarm --status --host ml-server
vamp swarm --merge --host ml-server
```

### Connection Resilience

By default, vamp uses standard SSH. The remote tmux session persists even if your connection drops - just reconnect with `vamp attach --host`.

For better connection resilience, you can configure mosh or autossh:

```bash
# In ~/.config/vamp/config
export VAMP_SSH_MODE="mosh"    # Use mosh for mobile connections
export VAMP_SSH_MODE="autossh" # Auto-reconnect on drops
```

### Remote Shell Aliases

| Alias | Command | Description |
|-------|---------|-------------|
| `vr <target>` | `vamp ssh` | Start remote session |
| `vrl` | `vamp list --remote` | List remote sessions |
| `vrm` | `vamp remotes` | Manage remotes |
| `vrt` | `vamp remotes test` | Test connectivity |

## Tmux Session Settings

Vamp configures each tmux session with:
- `mouse on` - enables mouse scrolling, pane selection, border dragging
- `focus-events on` - better iTerm2 integration
- Status bar showing `vamp v{VERSION} | HH:MM`

**iTerm2 Requirement:** For mouse support, enable "Mouse reporting" in iTerm2 → Preferences → Profiles → Terminal.

## Yazi File Viewer

Yazi config at `~/.config/yazi/yazi.toml`:
- Git integration enabled - shows file status indicators (M=modified, A=added, D=deleted, etc.)
- Column ratio `[0, 2, 3]` - hides parent dir to maximize space in split pane
- Line wrapping enabled for code preview

**File openers:**
- `Enter` or `o` - Opens in bat (syntax-highlighted viewer)
- `Shift+O` - Menu to choose between bat, Cursor, or micro
- `q` in bat/micro - Returns to yazi

## Versioning

Version is defined in `bin/vamp` as `VAMP_VERSION`. Follow semantic versioning:
- **MAJOR** (x.0.0) - Breaking changes
- **MINOR** (0.x.0) - New features, backward compatible
- **PATCH** (0.0.x) - Bug fixes, backward compatible

Increment the version when adding features or fixes. The version displays in the tmux status bar.

## Dependencies

Required: tmux, Claude Code CLI
Recommended: yazi, htop, fzf, jq, beads, bv (beads_viewer), bat
