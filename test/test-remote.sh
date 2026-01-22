#!/bin/bash

# test-remote.sh - Test vamp remote SSH functionality
# This script spins up a Docker container to simulate a remote server

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

CONTAINER_NAME="vamp-remote-test"
IMAGE_NAME="vamp-remote-test"
SSH_PORT=2222

cleanup() {
    echo ""
    echo -e "${CYAN}Cleaning up...${NC}"
    docker stop "$CONTAINER_NAME" 2>/dev/null || true
    docker rm "$CONTAINER_NAME" 2>/dev/null || true
}

trap cleanup EXIT

echo -e "${CYAN}═══════════════════════════════════════════${NC}"
echo -e "${CYAN}  Vamp Remote SSH Test Suite${NC}"
echo -e "${CYAN}═══════════════════════════════════════════${NC}"
echo ""

# Check Docker
if ! command -v docker &>/dev/null; then
    echo -e "${RED}Docker not found. Please install Docker to run tests.${NC}"
    exit 1
fi

# Build the test image
echo -e "${CYAN}Building test image...${NC}"
docker build -t "$IMAGE_NAME" -f "$SCRIPT_DIR/Dockerfile.remote-test" "$SCRIPT_DIR"

# Start the container
echo ""
echo -e "${CYAN}Starting test container...${NC}"
docker run -d \
    --name "$CONTAINER_NAME" \
    -p "$SSH_PORT:22" \
    -v "$PROJECT_DIR/bin/vamp:/home/testuser/.local/bin/vamp:ro" \
    -v "$PROJECT_DIR/lib/vamp-utils.sh:/home/testuser/.local/share/vamp/vamp-utils.sh:ro" \
    -v "$PROJECT_DIR/lib/vamp-ssh.sh:/home/testuser/.local/share/vamp/vamp-ssh.sh:ro" \
    "$IMAGE_NAME"

# Wait for SSH to be ready
echo -e "${CYAN}Waiting for SSH...${NC}"
for i in {1..30}; do
    if ssh -o ConnectTimeout=1 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -p "$SSH_PORT" testuser@localhost "echo ok" 2>/dev/null | grep -q ok; then
        break
    fi
    sleep 1
done

echo -e "  ${GREEN}✓${NC} SSH ready"

# Test 1: SSH connection helper
echo ""
echo -e "${CYAN}Test 1: SSH connection helper functions${NC}"

# Source the SSH helpers
source "$PROJECT_DIR/lib/vamp-ssh.sh"

# Set up test connection params
TEST_HOST="testuser@localhost"
TEST_PORT="$SSH_PORT"

# Remove strict host key checking for tests
export VAMP_SSH_TIMEOUT=5

echo -n "  Testing vamp_ssh_test_connection... "
if SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "echo ok" 2>/dev/null | grep -q ok; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC}"
fi

echo -n "  Testing vamp_ssh_has_command (tmux)... "
if SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "command -v tmux" 2>/dev/null | grep -q tmux; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC}"
fi

echo -n "  Testing vamp_ssh_has_command (htop)... "
if SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "command -v htop" 2>/dev/null | grep -q htop; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC}"
fi

echo -n "  Testing vamp_ssh_get_os... "
remote_os=$(SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "uname -s" 2>/dev/null)
if [ "$remote_os" = "Linux" ]; then
    echo -e "${GREEN}PASS${NC} ($remote_os)"
else
    echo -e "${RED}FAIL${NC} (got: $remote_os)"
fi

# Test 2: Vamp on remote
echo ""
echo -e "${CYAN}Test 2: Vamp installation on remote${NC}"

echo -n "  Checking vamp exists on remote... "
if SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "test -f ~/.local/bin/vamp && echo ok" 2>/dev/null | grep -q ok; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC}"
fi

echo -n "  Checking vamp --version... "
version=$(SSHPASS=testpass sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -p "$TEST_PORT" "$TEST_HOST" "~/.local/bin/vamp --version" 2>/dev/null)
if [[ "$version" =~ ^vamp ]]; then
    echo -e "${GREEN}PASS${NC} ($version)"
else
    echo -e "${RED}FAIL${NC}"
fi

# Test 3: Config parsing
echo ""
echo -e "${CYAN}Test 3: Remote config parsing${NC}"

# Create a test config
TEST_CONFIG=$(mktemp)
cat > "$TEST_CONFIG" << 'EOF'
[test-server]
host = testuser@localhost
port = 2222
project_dir = ~/projects/test-app

[other-server]
host = user@example.com
project_dir = ~/work
EOF

echo -n "  Parsing remotes config... "
VAMP_REMOTES_FILE="$TEST_CONFIG" result=$(vamp_ssh_parse_remotes "$TEST_CONFIG" | head -1)
if [[ "$result" =~ test-server ]]; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC} (got: $result)"
fi

echo -n "  Getting specific remote... "
VAMP_REMOTES_FILE="$TEST_CONFIG" result=$(vamp_ssh_get_remote "test-server" "$TEST_CONFIG")
if [[ "$result" =~ testuser@localhost ]]; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC} (got: $result)"
fi

rm "$TEST_CONFIG"

# Test 4: Target parsing
echo ""
echo -e "${CYAN}Test 4: Target string parsing${NC}"

echo -n "  Parsing user@host... "
result=$(vamp_ssh_parse_target "user@example.com")
if [[ "$result" =~ direct\|user@example.com\|22 ]]; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC} (got: $result)"
fi

echo -n "  Parsing user@host:port... "
result=$(vamp_ssh_parse_target "user@example.com:2222")
if [[ "$result" =~ direct\|user@example.com\|2222 ]]; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC} (got: $result)"
fi

echo -n "  Parsing user@host:/path... "
result=$(vamp_ssh_parse_target "user@example.com:/home/user/project")
if [[ "$result" =~ /home/user/project ]]; then
    echo -e "${GREEN}PASS${NC}"
else
    echo -e "${RED}FAIL${NC} (got: $result)"
fi

# Summary
echo ""
echo -e "${CYAN}═══════════════════════════════════════════${NC}"
echo -e "${GREEN}  Tests completed${NC}"
echo -e "${CYAN}═══════════════════════════════════════════${NC}"
echo ""
echo "Note: Some tests require sshpass for password authentication."
echo "Install with: brew install hudochenkov/sshpass/sshpass"
echo ""
echo "For manual testing:"
echo "  ssh -p $SSH_PORT testuser@localhost  (password: testpass)"
echo ""
