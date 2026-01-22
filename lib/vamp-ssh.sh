#!/bin/bash

# vamp-ssh.sh: SSH helper functions for remote vamp sessions
# This library provides functions for connecting to and managing remote hosts

# ============================================
# Configuration
# ============================================

VAMP_REMOTES_FILE="${VAMP_REMOTES_FILE:-$HOME/.config/vamp/remotes.conf}"
VAMP_SSH_TIMEOUT="${VAMP_SSH_TIMEOUT:-10}"
VAMP_SSH_MODE="${VAMP_SSH_MODE:-ssh}"  # ssh, mosh, autossh

# ============================================
# Security Functions
# ============================================

# Check and warn about insecure config file permissions
# Usage: vamp_ssh_check_config_permissions "/path/to/config"
vamp_ssh_check_config_permissions() {
    local config_file="$1"

    if [ ! -f "$config_file" ]; then
        return 0
    fi

    # Get file permissions (works on both macOS and Linux)
    local perms=$(stat -f "%Lp" "$config_file" 2>/dev/null || stat -c "%a" "$config_file" 2>/dev/null)

    # Config should not be world-readable (should be 600 or 640)
    if [[ "$perms" =~ [0-9][0-9][4-7]$ ]]; then
        echo "WARNING: Config file $config_file is world-readable (permissions: $perms)" >&2
        echo "         Consider: chmod 600 $config_file" >&2
        return 1
    fi

    return 0
}

# Secure a config file's permissions
# Usage: vamp_ssh_secure_config "/path/to/config"
vamp_ssh_secure_config() {
    local config_file="$1"

    if [ -f "$config_file" ]; then
        chmod 600 "$config_file"
        echo "Secured permissions on $config_file" >&2
    fi
}

# Validate SSH key path (prevent path traversal and injection)
# Usage: vamp_ssh_validate_key_path "/path/to/key"
vamp_ssh_validate_key_path() {
    local key_path="$1"

    # Empty is OK (no key specified)
    [ -z "$key_path" ] && return 0

    # Expand tilde
    key_path="${key_path/#\~/$HOME}"

    # SECURITY: Check for path traversal attempts
    if [[ "$key_path" =~ \.\. ]]; then
        echo "ERROR: Key path contains path traversal (..)." >&2
        return 1
    fi

    # SECURITY: Reject shell metacharacters
    if [[ "$key_path" =~ [\$\`\|\;\&\<\>\(\)\{\}\[\]\!\#\*\?] ]]; then
        echo "ERROR: Key path contains invalid characters" >&2
        return 1
    fi

    # Key must be an absolute path after expansion
    if [[ ! "$key_path" =~ ^/ ]]; then
        echo "ERROR: Key path must be absolute" >&2
        return 1
    fi

    # Key should be in a reasonable location
    # Allow: ~/.ssh/*, /etc/ssh/*, /home/*/.ssh/*
    if [[ ! "$key_path" =~ ^($HOME/\.ssh/|/etc/ssh/|/home/[^/]+/\.ssh/) ]]; then
        echo "WARNING: Key path is outside standard SSH directories" >&2
        # Don't fail, just warn - user might have valid reasons
    fi

    return 0
}

# Validate hostname format (prevent command injection)
# Usage: vamp_ssh_validate_host "user@hostname"
vamp_ssh_validate_host() {
    local host="$1"

    # Must contain @
    if [[ ! "$host" =~ @ ]]; then
        # Could be just a hostname
        if [[ ! "$host" =~ ^[a-zA-Z0-9._-]+$ ]]; then
            echo "ERROR: Invalid hostname format" >&2
            return 1
        fi
        return 0
    fi

    # Validate user@host format
    # User: alphanumeric, underscore, dash
    # Host: alphanumeric, dots, dashes (hostname or IP)
    if [[ ! "$host" =~ ^[a-zA-Z0-9_-]+@[a-zA-Z0-9._-]+$ ]]; then
        echo "ERROR: Invalid user@host format" >&2
        return 1
    fi

    return 0
}

# ============================================
# Remote Host Configuration
# ============================================
# Config file format (~/.config/vamp/remotes.conf):
#
# [ml-server]
# host = user@192.168.1.100
# port = 22
# key = ~/.ssh/ml_key
# project_dir = ~/workspace
#
# [gpu-box]
# host = ubuntu@gpu.example.com
# project_dir = ~/projects

# Parse remotes config file
# Returns: associative array style output "name|host|port|key|project_dir"
vamp_ssh_parse_remotes() {
    local config_file="$1"
    [ -f "$config_file" ] || return 1

    local current_name=""
    local host="" port="22" key="" project_dir="~"

    while IFS= read -r line || [ -n "$line" ]; do
        # Skip comments and empty lines
        [[ "$line" =~ ^[[:space:]]*# ]] && continue
        [[ -z "${line// }" ]] && continue

        # Section header [name]
        if [[ "$line" =~ ^\[([^\]]+)\] ]]; then
            # Output previous section if exists
            if [ -n "$current_name" ]; then
                echo "$current_name|$host|$port|$key|$project_dir"
            fi
            current_name="${BASH_REMATCH[1]}"
            host="" port="22" key="" project_dir="~"
            continue
        fi

        # Key = value pairs
        if [[ "$line" =~ ^[[:space:]]*([^=]+)[[:space:]]*=[[:space:]]*(.+)[[:space:]]*$ ]]; then
            local k="${BASH_REMATCH[1]}"
            local v="${BASH_REMATCH[2]}"
            # Trim whitespace
            k="${k%"${k##*[![:space:]]}"}"
            v="${v%"${v##*[![:space:]]}"}"

            case "$k" in
                host) host="$v" ;;
                port) port="$v" ;;
                key) key="$v" ;;
                project_dir) project_dir="$v" ;;
            esac
        fi
    done < "$config_file"

    # Output last section
    if [ -n "$current_name" ]; then
        echo "$current_name|$host|$port|$key|$project_dir"
    fi
}

# Get a specific remote's configuration
# Usage: vamp_ssh_get_remote "ml-server"
# Returns: "host|port|key|project_dir" or empty if not found
vamp_ssh_get_remote() {
    local name="$1"
    local config_file="${2:-$VAMP_REMOTES_FILE}"

    [ -f "$config_file" ] || return 1

    vamp_ssh_parse_remotes "$config_file" | while IFS='|' read -r n h p k d; do
        if [ "$n" = "$name" ]; then
            echo "$h|$p|$k|$d"
            return 0
        fi
    done
}

# List all configured remotes
# Usage: vamp_ssh_list_remotes
vamp_ssh_list_remotes() {
    local config_file="${1:-$VAMP_REMOTES_FILE}"

    if [ ! -f "$config_file" ]; then
        return 1
    fi

    # SECURITY: Check config file permissions
    vamp_ssh_check_config_permissions "$config_file"

    vamp_ssh_parse_remotes "$config_file"
}

# ============================================
# SSH Connection Functions
# ============================================

# Build SSH command with options
# Usage: vamp_ssh_build_cmd "user@host" "22" "~/.ssh/key"
vamp_ssh_build_cmd() {
    local host="$1"
    local port="${2:-22}"
    local key="$3"

    local cmd="ssh"

    # SECURITY: Validate timeout is numeric only (prevent option injection)
    local timeout="${VAMP_SSH_TIMEOUT:-10}"
    if [[ ! "$timeout" =~ ^[0-9]+$ ]]; then
        echo "ERROR: VAMP_SSH_TIMEOUT must be numeric" >&2
        timeout=10
    fi

    # SECURITY: Core hardening options
    cmd+=" -o ConnectTimeout=$timeout"
    cmd+=" -o BatchMode=yes"

    # SECURITY: Host key verification - require known hosts
    # Use 'ask' to prompt for unknown hosts rather than auto-accepting
    cmd+=" -o StrictHostKeyChecking=ask"

    # SECURITY: Disable agent forwarding - prevents credential theft
    cmd+=" -o ForwardAgent=no"

    # SECURITY: Disable X11 forwarding - prevents X11 attacks
    cmd+=" -o ForwardX11=no"

    # SECURITY: Disable TCP forwarding - no tunnels
    cmd+=" -o AllowTcpForwarding=no"

    # SECURITY: Disable stream local forwarding
    cmd+=" -o AllowStreamLocalForwarding=no"

    # SECURITY: No escape character (prevents ~C escape to open ports)
    cmd+=" -o EscapeChar=none"

    # Port
    [ "$port" != "22" ] && cmd+=" -p $port"

    # Key file
    if [ -n "$key" ]; then
        # SECURITY: Validate key path before use
        if ! vamp_ssh_validate_key_path "$key"; then
            # Error already printed by validation function
            return 1
        fi

        # Expand tilde
        key="${key/#\~/$HOME}"
        if [ -f "$key" ]; then
            # SECURITY: Verify key file permissions
            local perms=$(stat -f "%Lp" "$key" 2>/dev/null || stat -c "%a" "$key" 2>/dev/null)
            if [ "$perms" != "600" ] && [ "$perms" != "400" ]; then
                echo "WARNING: SSH key $key has insecure permissions ($perms). Should be 600." >&2
            fi
            cmd+=" -i $key"
        fi
    fi

    cmd+=" $host"
    echo "$cmd"
}

# Test SSH connectivity to a host
# Usage: vamp_ssh_test_connection "user@host" [port] [key]
# Returns: 0 if successful, 1 if failed
vamp_ssh_test_connection() {
    local host="$1"
    local port="${2:-22}"
    local key="$3"

    # SECURITY: Validate host format
    if ! vamp_ssh_validate_host "$host"; then
        return 1
    fi

    # SECURITY: Validate port is numeric
    if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        echo "ERROR: Invalid port number" >&2
        return 1
    fi

    local ssh_cmd=$(vamp_ssh_build_cmd "$host" "$port" "$key")

    # Test with a simple command
    if $ssh_cmd "echo ok" &>/dev/null; then
        return 0
    else
        return 1
    fi
}

# Execute a command on remote host
# Usage: vamp_ssh_exec "user@host" "command" [port] [key]
vamp_ssh_exec() {
    local host="$1"
    local command="$2"
    local port="${3:-22}"
    local key="$4"

    # SECURITY: Validate host format
    if ! vamp_ssh_validate_host "$host"; then
        return 1
    fi

    # SECURITY: Validate port is numeric
    if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        echo "ERROR: Invalid port number" >&2
        return 1
    fi

    local ssh_cmd=$(vamp_ssh_build_cmd "$host" "$port" "$key")

    $ssh_cmd "$command"
}

# Check if a command exists on remote
# Usage: vamp_ssh_has_command "user@host" "vamp" [port] [key]
vamp_ssh_has_command() {
    local host="$1"
    local cmd="$2"
    local port="${3:-22}"
    local key="$4"

    # SECURITY: Validate command name (alphanumeric, dash, underscore only)
    if [[ ! "$cmd" =~ ^[a-zA-Z0-9_-]+$ ]]; then
        echo "ERROR: Invalid command name" >&2
        return 1
    fi

    vamp_ssh_exec "$host" "command -v '$cmd' &>/dev/null" "$port" "$key"
}

# Get remote OS info
# Usage: vamp_ssh_get_os "user@host" [port] [key]
vamp_ssh_get_os() {
    local host="$1"
    local port="${2:-22}"
    local key="$3"

    vamp_ssh_exec "$host" "uname -s" "$port" "$key"
}

# Get tmux sessions on remote
# Usage: vamp_ssh_tmux_sessions "user@host" [port] [key]
vamp_ssh_tmux_sessions() {
    local host="$1"
    local port="${2:-22}"
    local key="$3"

    vamp_ssh_exec "$host" "tmux list-sessions -F '#{session_name}' 2>/dev/null | grep '^vamp-' || true" "$port" "$key"
}

# ============================================
# Remote Session Management
# ============================================

# Start a vamp session on remote
# Usage: vamp_ssh_start_session "user@host" "/path/to/project" [port] [key]
vamp_ssh_start_session() {
    local host="$1"
    local project_path="$2"
    local port="${3:-22}"
    local key="$4"

    local mode="${VAMP_SSH_MODE:-ssh}"

    case "$mode" in
        mosh)
            # Check if mosh is available
            if ! command -v mosh &>/dev/null; then
                echo "mosh not found locally, falling back to ssh"
                mode="ssh"
            elif ! vamp_ssh_has_command "$host" "mosh-server" "$port" "$key"; then
                echo "mosh-server not found on remote, falling back to ssh"
                mode="ssh"
            fi
            ;;
        autossh)
            # Check if autossh is available
            if ! command -v autossh &>/dev/null; then
                echo "autossh not found locally, falling back to ssh"
                mode="ssh"
            fi
            ;;
    esac

    case "$mode" in
        mosh)
            # Use mosh for resilient connection
            # SECURITY: Validate host format
            if ! vamp_ssh_validate_host "$host"; then
                return 1
            fi

            # SECURITY: Validate port
            if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
                echo "ERROR: Invalid port number" >&2
                return 1
            fi

            local mosh_opts=""
            [ "$port" != "22" ] && mosh_opts+=" --ssh=\"ssh -p $port -o ForwardAgent=no -o ForwardX11=no\""
            if [ -n "$key" ]; then
                key="${key/#\~/$HOME}"
                [ -f "$key" ] && mosh_opts+=" --ssh=\"ssh -i $key -o ForwardAgent=no -o ForwardX11=no\""
            fi

            # SECURITY: Sanitize project path - escape single quotes
            local safe_path=$(vamp_ssh_escape_path "$project_path")

            mosh $mosh_opts "$host" -- bash -c "cd '${safe_path}' && vamp"
            ;;

        autossh)
            # SECURITY: Validate host format
            if ! vamp_ssh_validate_host "$host"; then
                return 1
            fi

            # SECURITY: Validate port
            if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
                echo "ERROR: Invalid port number" >&2
                return 1
            fi

            # SECURITY: Validate timeout is numeric
            local timeout="${VAMP_SSH_TIMEOUT:-10}"
            if [[ ! "$timeout" =~ ^[0-9]+$ ]]; then
                echo "ERROR: VAMP_SSH_TIMEOUT must be numeric" >&2
                timeout=10
            fi

            # Use autossh for auto-reconnect
            local ssh_opts="-t"
            ssh_opts+=" -o ConnectTimeout=$timeout"
            ssh_opts+=" -o StrictHostKeyChecking=ask"
            ssh_opts+=" -o ServerAliveInterval=30"
            ssh_opts+=" -o ServerAliveCountMax=3"
            # SECURITY: Disable forwarding
            ssh_opts+=" -o ForwardAgent=no"
            ssh_opts+=" -o ForwardX11=no"
            ssh_opts+=" -o AllowTcpForwarding=no"
            ssh_opts+=" -o AllowStreamLocalForwarding=no"
            ssh_opts+=" -o EscapeChar=none"

            [ "$port" != "22" ] && ssh_opts+=" -p $port"

            if [ -n "$key" ]; then
                key="${key/#\~/$HOME}"
                [ -f "$key" ] && ssh_opts+=" -i $key"
            fi

            # SECURITY: Sanitize project path - escape single quotes
            local safe_path=$(vamp_ssh_escape_path "$project_path")

            # autossh monitoring port (0 = disable, let ssh handle keepalive)
            export AUTOSSH_PORT=0
            autossh -M 0 $ssh_opts "$host" "cd '${safe_path}' && vamp"
            ;;

        *)
            # SECURITY: Validate host format
            if ! vamp_ssh_validate_host "$host"; then
                return 1
            fi

            # SECURITY: Validate port
            if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
                echo "ERROR: Invalid port number" >&2
                return 1
            fi

            # SECURITY: Validate timeout is numeric
            local timeout="${VAMP_SSH_TIMEOUT:-10}"
            if [[ ! "$timeout" =~ ^[0-9]+$ ]]; then
                echo "ERROR: VAMP_SSH_TIMEOUT must be numeric" >&2
                timeout=10
            fi

            # Standard SSH
            local ssh_opts="-t"  # Force TTY allocation
            ssh_opts+=" -o ConnectTimeout=$timeout"
            ssh_opts+=" -o StrictHostKeyChecking=ask"
            ssh_opts+=" -o ServerAliveInterval=60"
            ssh_opts+=" -o ServerAliveCountMax=3"
            # SECURITY: Disable forwarding
            ssh_opts+=" -o ForwardAgent=no"
            ssh_opts+=" -o ForwardX11=no"
            ssh_opts+=" -o AllowTcpForwarding=no"
            ssh_opts+=" -o AllowStreamLocalForwarding=no"
            ssh_opts+=" -o EscapeChar=none"

            [ "$port" != "22" ] && ssh_opts+=" -p $port"

            if [ -n "$key" ]; then
                key="${key/#\~/$HOME}"
                [ -f "$key" ] && ssh_opts+=" -i $key"
            fi

            # SECURITY: Sanitize project path - escape single quotes
            local safe_path=$(vamp_ssh_escape_path "$project_path")

            # Start vamp on remote
            ssh $ssh_opts "$host" "cd '${safe_path}' && vamp"
            ;;
    esac
}

# Attach to existing vamp session on remote
# Usage: vamp_ssh_attach_session "user@host" "session-name" [port] [key]
vamp_ssh_attach_session() {
    local host="$1"
    local session_name="$2"
    local port="${3:-22}"
    local key="$4"

    # SECURITY: Validate host format
    if ! vamp_ssh_validate_host "$host"; then
        return 1
    fi

    # SECURITY: Validate port is numeric and in range
    if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        echo "ERROR: Invalid port number" >&2
        return 1
    fi

    # SECURITY: Validate session name (alphanumeric, dash, underscore only)
    if [[ ! "$session_name" =~ ^[a-zA-Z0-9_-]+$ ]]; then
        echo "ERROR: Invalid session name. Only alphanumeric, dash, and underscore allowed." >&2
        return 1
    fi

    # SECURITY: Validate timeout is numeric
    local timeout="${VAMP_SSH_TIMEOUT:-10}"
    if [[ ! "$timeout" =~ ^[0-9]+$ ]]; then
        echo "ERROR: VAMP_SSH_TIMEOUT must be numeric" >&2
        timeout=10
    fi

    # Build SSH command for interactive session
    local ssh_opts="-t"
    ssh_opts+=" -o ConnectTimeout=$timeout"
    ssh_opts+=" -o StrictHostKeyChecking=ask"
    # SECURITY: Disable forwarding
    ssh_opts+=" -o ForwardAgent=no"
    ssh_opts+=" -o ForwardX11=no"
    ssh_opts+=" -o AllowTcpForwarding=no"
    ssh_opts+=" -o AllowStreamLocalForwarding=no"
    ssh_opts+=" -o EscapeChar=none"

    [ "$port" != "22" ] && ssh_opts+=" -p $port"

    if [ -n "$key" ]; then
        key="${key/#\~/$HOME}"
        [ -f "$key" ] && ssh_opts+=" -i $key"
    fi

    # Attach to tmux session
    ssh $ssh_opts "$host" "tmux attach-session -t 'vamp-$session_name'"
}

# Kill a vamp session on remote
# Usage: vamp_ssh_kill_session "user@host" "session-name" [port] [key]
vamp_ssh_kill_session() {
    local host="$1"
    local session_name="$2"
    local port="${3:-22}"
    local key="$4"

    # SECURITY: Validate session name (alphanumeric, dash, underscore only)
    if [[ ! "$session_name" =~ ^[a-zA-Z0-9_-]+$ ]]; then
        echo "ERROR: Invalid session name. Only alphanumeric, dash, and underscore allowed." >&2
        return 1
    fi

    vamp_ssh_exec "$host" "tmux kill-session -t 'vamp-$session_name'" "$port" "$key"
}

# ============================================
# Utility Functions
# ============================================

# Escape a string for safe use in single-quoted shell commands
# Usage: vamp_ssh_escape_path "/path/with'quote"
# Returns: escaped string safe for: '$result'
vamp_ssh_escape_path() {
    local path="$1"
    # Escape single quotes: ' becomes '\''
    # This closes the quote, adds escaped quote, reopens quote
    echo "${path//\'/\'\\\'\'}"
}

# Parse a remote target string
# Formats supported:
#   - "remote-name" (looks up in config)
#   - "remote-name:/path/to/project"
#   - "user@host" (direct SSH)
#   - "user@host:/path/to/project"
#   - "user@host:port" (with port)
#   - "user@host:port:/path"
# Returns: "type|host|port|key|project_dir"
#   type: "config" or "direct"
vamp_ssh_parse_target() {
    local target="$1"

    # Check if it's a configured remote name (no @ sign, no colon at start)
    if [[ ! "$target" =~ @ ]] && [[ ! "$target" =~ ^[^:]+:[0-9]+: ]]; then
        # Could be "remote-name" or "remote-name:/path"
        local name="${target%%:*}"
        local path="${target#*:}"
        [ "$path" = "$target" ] && path=""

        # Try to look up in config
        local remote_info=$(vamp_ssh_get_remote "$name")
        if [ -n "$remote_info" ]; then
            IFS='|' read -r host port key default_dir <<< "$remote_info"
            local project_dir="${path:-$default_dir}"
            echo "config|$host|$port|$key|$project_dir"
            return 0
        fi
    fi

    # Direct SSH format: user@host[:port][:/path]
    if [[ "$target" =~ @ ]]; then
        local user_host="${target%%:*}"
        local remainder="${target#*:}"
        [ "$remainder" = "$target" ] && remainder=""

        local port="22"
        local path=""

        if [ -n "$remainder" ]; then
            # Check if remainder starts with a number (port)
            if [[ "$remainder" =~ ^([0-9]+)(:.+)?$ ]]; then
                port="${BASH_REMATCH[1]}"
                path="${BASH_REMATCH[2]#:}"
            else
                # It's a path
                path="$remainder"
            fi
        fi

        echo "direct|$user_host|$port||$path"
        return 0
    fi

    # Unknown format
    return 1
}

# Expand tilde in path on remote
# Usage: vamp_ssh_expand_path "user@host" "~/projects" [port] [key]
vamp_ssh_expand_path() {
    local host="$1"
    local path="$2"
    local port="${3:-22}"
    local key="$4"

    if [[ "$path" =~ ^~ ]]; then
        # SECURITY: Only allow ~ followed by / or end of string
        # Reject paths with shell metacharacters
        if [[ "$path" =~ ^~(/[a-zA-Z0-9._/-]*)?$ ]]; then
            # Safe: just ~ or ~/path with safe characters
            # Get remote home directory
            local remote_home=$(vamp_ssh_exec "$host" 'echo "$HOME"' "$port" "$key")
            # Replace ~ with actual home path
            local expanded="${path/#\~/$remote_home}"
            echo "$expanded"
        else
            # SECURITY: Reject paths with potentially dangerous characters
            echo "ERROR: Path contains unsafe characters: $path" >&2
            return 1
        fi
    else
        # For non-tilde paths, validate they don't contain shell metacharacters
        if [[ "$path" =~ [\$\`\|\;\&\<\>\(\)\{\}\[\]\!\#] ]]; then
            echo "ERROR: Path contains shell metacharacters: $path" >&2
            return 1
        fi
        echo "$path"
    fi
}

# ============================================
# Project Path Mapping
# ============================================
# Maps local project paths to remote paths
# Config file: .vamp/remote or ~/.config/vamp/path-mappings.conf
#
# Per-project .vamp/remote format:
#   [ml-server]
#   remote_path = ~/workspace/myproject
#
# Global path-mappings.conf format:
#   /Users/dane/Projects/myapp|ml-server|~/workspace/myapp
#   /Users/dane/Projects/*|gpu-box|~/projects

# Get remote path for a local path
# Usage: vamp_ssh_get_remote_path "remote-name" "/local/path"
# Returns: remote path or empty if no mapping
vamp_ssh_get_remote_path() {
    local remote_name="$1"
    local local_path="$2"

    # Resolve to absolute path
    local_path=$(cd "$local_path" 2>/dev/null && pwd) || local_path="$local_path"

    # Check for per-project .vamp/remote config
    if [ -f "$local_path/.vamp/remote" ]; then
        local remote_path=""
        local in_section=""

        while IFS= read -r line || [ -n "$line" ]; do
            # Skip comments and empty lines
            [[ "$line" =~ ^[[:space:]]*# ]] && continue
            [[ -z "${line// }" ]] && continue

            # Section header [name]
            if [[ "$line" =~ ^\[([^\]]+)\] ]]; then
                in_section="${BASH_REMATCH[1]}"
                continue
            fi

            # Key = value pairs (in matching section)
            if [ "$in_section" = "$remote_name" ]; then
                if [[ "$line" =~ ^[[:space:]]*remote_path[[:space:]]*=[[:space:]]*(.+)[[:space:]]*$ ]]; then
                    remote_path="${BASH_REMATCH[1]}"
                    remote_path="${remote_path%"${remote_path##*[![:space:]]}"}"  # trim trailing
                    echo "$remote_path"
                    return 0
                fi
            fi
        done < "$local_path/.vamp/remote"
    fi

    # Check global path mappings
    local mappings_file="$HOME/.config/vamp/path-mappings.conf"
    if [ -f "$mappings_file" ]; then
        while IFS='|' read -r pattern remote rpath; do
            # Skip comments and empty lines
            [[ "$pattern" =~ ^[[:space:]]*# ]] && continue
            [[ -z "${pattern// }" ]] && continue

            # Check if remote matches
            [ "$remote" != "$remote_name" ] && continue

            # Check if pattern matches local path
            # Support wildcards with glob matching
            if [[ "$local_path" == $pattern ]]; then
                echo "$rpath"
                return 0
            fi
        done < "$mappings_file"
    fi

    # No mapping found
    return 1
}

# Get local path for a remote path
# Usage: vamp_ssh_get_local_path "remote-name" "/remote/path"
# Returns: local path or empty if no mapping
vamp_ssh_get_local_path() {
    local remote_name="$1"
    local remote_path="$2"

    # Check global path mappings (reverse lookup)
    local mappings_file="$HOME/.config/vamp/path-mappings.conf"
    if [ -f "$mappings_file" ]; then
        while IFS='|' read -r pattern remote rpath; do
            # Skip comments and empty lines
            [[ "$pattern" =~ ^[[:space:]]*# ]] && continue
            [[ -z "${pattern// }" ]] && continue

            # Check if remote matches
            [ "$remote" != "$remote_name" ] && continue

            # Check if remote path matches
            if [[ "$remote_path" == $rpath ]] || [[ "$remote_path" == "$rpath"* ]]; then
                # Replace remote prefix with local prefix
                local local_path="${remote_path/$rpath/$pattern}"
                # Handle wildcards in pattern
                local_path="${local_path%/\*}"
                echo "$local_path"
                return 0
            fi
        done < "$mappings_file"
    fi

    return 1
}

# Initialize per-project remote config
# Usage: vamp_ssh_init_remote_config "remote-name" "/remote/path"
vamp_ssh_init_remote_config() {
    local remote_name="$1"
    local remote_path="$2"
    local local_path="${3:-$(pwd)}"

    # SECURITY: Validate remote_name (alphanumeric, dash, underscore only)
    # Prevents config injection via section headers
    if [[ ! "$remote_name" =~ ^[a-zA-Z0-9_-]+$ ]]; then
        echo "ERROR: Invalid remote name. Only alphanumeric, dash, and underscore allowed." >&2
        return 1
    fi

    # SECURITY: Validate remote_path doesn't contain newlines or config metacharacters
    if [[ "$remote_path" =~ $'\n' ]] || [[ "$remote_path" =~ [\[\]] ]]; then
        echo "ERROR: Remote path contains invalid characters" >&2
        return 1
    fi

    # SECURITY: Validate local_path doesn't contain dangerous characters
    if [[ "$local_path" =~ $'\n' ]]; then
        echo "ERROR: Local path contains invalid characters" >&2
        return 1
    fi

    mkdir -p "$local_path/.vamp"

    cat > "$local_path/.vamp/remote" << EOF
# Vamp remote path mapping
# Maps this local project to a path on remote machines

[$remote_name]
remote_path = $remote_path
EOF

    # SECURITY: Set restrictive permissions on config file
    chmod 600 "$local_path/.vamp/remote"

    # Add to gitignore if not already
    if [ -f "$local_path/.gitignore" ]; then
        if ! grep -q "^\.vamp/" "$local_path/.gitignore" 2>/dev/null; then
            echo -e "\n# Vamp local config\n.vamp/" >> "$local_path/.gitignore"
        fi
    fi

    echo "Created $local_path/.vamp/remote"
}

# Check remote for vamp prerequisites
# Usage: vamp_ssh_check_prereqs "user@host" [port] [key]
# Returns status and missing tools
vamp_ssh_check_prereqs() {
    local host="$1"
    local port="${2:-22}"
    local key="$3"

    local missing=()

    # Required
    vamp_ssh_has_command "$host" "tmux" "$port" "$key" || missing+=("tmux")
    vamp_ssh_has_command "$host" "vamp" "$port" "$key" || missing+=("vamp")

    # Check for Claude Code
    vamp_ssh_has_command "$host" "claude" "$port" "$key" || missing+=("claude")

    if [ ${#missing[@]} -gt 0 ]; then
        echo "${missing[*]}"
        return 1
    fi

    return 0
}
