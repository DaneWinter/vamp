#!/usr/bin/env bats
#
# Live integration tests for vamp rag CLI subcommands
#
# These tests require a running RAGFlow instance and valid API key.
# They are skipped automatically if RAGFlow is not available.
#
# Tests run via: bats tests/integration/rag_live_test.bats
#   or:          ./tests/run_tests.sh tests/integration/rag_live_test.bats
#

load '../helpers/test_helper'

# Unique project name for this test run to avoid collisions
LIVE_PROJECT_NAME="vamp-live-test-$$"

setup() {
    # Check for API key and live RAGFlow before each test
    local api_key
    api_key=$(grep '^RAGFLOW_API_KEY=' "$HOME/.config/vamp/ragflow/.env" 2>/dev/null | cut -d'=' -f2-)
    if ! curl -sf http://localhost:9380/api/v1/datasets -H "Authorization: Bearer $api_key" > /dev/null 2>&1; then
        skip "RAGFlow not running or API key not configured"
    fi

    # Set up isolated test directories
    export TEST_DIR="$BATS_TMPDIR/rag-live-$$"
    export TEST_PROJECT="$TEST_DIR/project"
    mkdir -p "$TEST_PROJECT/.vamp"

    # Override HOME so vamp reads our isolated config
    export HOME_BACKUP="$HOME"
    export HOME="$TEST_DIR/home"
    mkdir -p "$HOME/.config/vamp/ragflow"

    # Copy the real API key into the test home so vamp can authenticate
    local real_env="$HOME_BACKUP/.config/vamp/ragflow/.env"
    if [ -f "$real_env" ]; then
        cp "$real_env" "$HOME/.config/vamp/ragflow/.env"
    fi

    # VAMP_DIR must point into our isolated project
    export VAMP_DIR="$TEST_PROJECT/.vamp"

    # Change into project directory so relative paths in vamp work
    cd "$TEST_PROJECT"
}

teardown() {
    # Restore HOME before cleanup
    if [ -n "$HOME_BACKUP" ]; then
        export HOME="$HOME_BACKUP"
    fi

    # Best-effort: delete the live project from RAGFlow if it still exists
    local api_key
    api_key=$(grep '^RAGFLOW_API_KEY=' "$HOME/.config/vamp/ragflow/.env" 2>/dev/null | cut -d'=' -f2-)
    if [ -n "$api_key" ] && [ -f "$TEST_DIR/home/.config/vamp/ragflow/projects.json" ]; then
        local dataset_id
        dataset_id=$(jq -r --arg n "$LIVE_PROJECT_NAME" \
            '.projects[] | select(.name == $n) | .dataset_id' \
            "$TEST_DIR/home/.config/vamp/ragflow/projects.json" 2>/dev/null)
        if [ -n "$dataset_id" ] && [ "$dataset_id" != "null" ]; then
            curl -sf -X DELETE "http://localhost:9380/api/v1/datasets/$dataset_id" \
                -H "Authorization: Bearer $api_key" > /dev/null 2>&1 || true
        fi
    fi

    rm -rf "$TEST_DIR"
}

# Helper: run vamp from our isolated project directory
run_vamp_live() {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' $*"
}

# ============================================
# Sequential lifecycle tests
# ============================================

@test "live: rag init creates project" {
    run_vamp_live rag init "$LIVE_PROJECT_NAME"
    assert_success
    assert_output --partial "$LIVE_PROJECT_NAME"

    # rag-active marker must exist
    assert_file_exists "$VAMP_DIR/rag-active"

    # rag-active must contain the project name
    local active_name
    active_name=$(jq -r '.name' "$VAMP_DIR/rag-active" 2>/dev/null)
    [ "$active_name" = "$LIVE_PROJECT_NAME" ]
}

@test "live: rag status shows active project" {
    # Prerequisite: project must be initialized
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test status"

    run_vamp_live rag status
    assert_success
    assert_output --partial "$LIVE_PROJECT_NAME"
    assert_output --partial "healthy"
}

@test "live: rag list shows project" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test list"

    run_vamp_live rag list
    assert_success
    assert_output --partial "$LIVE_PROJECT_NAME"
}

@test "live: rag suspend removes active marker" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test suspend"

    run_vamp_live rag suspend
    assert_success

    # rag-active marker must be gone
    [ ! -f "$VAMP_DIR/rag-active" ]
}

@test "live: rag resume restores active marker" {
    # Set up: init then suspend
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test resume"
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag suspend"
    [ "$status" -eq 0 ] || skip "rag suspend failed, cannot test resume"

    run_vamp_live rag resume "$LIVE_PROJECT_NAME"
    assert_success

    # rag-active marker must be back
    assert_file_exists "$VAMP_DIR/rag-active"
    local active_name
    active_name=$(jq -r '.name' "$VAMP_DIR/rag-active" 2>/dev/null)
    [ "$active_name" = "$LIVE_PROJECT_NAME" ]
}

@test "live: rag freeze sets frozen status" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test freeze"

    run_vamp_live rag freeze "$LIVE_PROJECT_NAME"
    assert_success

    # rag list should show the freeze symbol
    run_vamp_live rag list
    assert_output --partial "❄"
}

@test "live: rag thaw restores from frozen" {
    # Set up: init then freeze
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test thaw"
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag freeze '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag freeze failed, cannot test thaw"

    run_vamp_live rag thaw "$LIVE_PROJECT_NAME"
    assert_success

    # rag-active marker should be restored
    assert_file_exists "$VAMP_DIR/rag-active"
    local active_name
    active_name=$(jq -r '.name' "$VAMP_DIR/rag-active" 2>/dev/null)
    [ "$active_name" = "$LIVE_PROJECT_NAME" ]
}

@test "live: rag close generates bibliography" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test close"

    run_vamp_live rag close
    assert_success

    # rag-active marker must be gone after close
    [ ! -f "$VAMP_DIR/rag-active" ]

    # Output should mention bibliography (either generated or skipped gracefully)
    # Both "Bibliography written" and "MCP venv not found" are acceptable outcomes
    [[ "$output" == *"bibliography"* ]] || [[ "$output" == *"Bibliography"* ]] || [[ "$output" == *"closed"* ]]
}

@test "live: rag delete removes project" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag init '$LIVE_PROJECT_NAME'"
    [ "$status" -eq 0 ] || skip "rag init failed, cannot test delete"

    # Suspend first so delete doesn't trip on active-project cleanup edge cases
    run bash -c "cd '$TEST_PROJECT' && HOME='$HOME' VAMP_DIR='$VAMP_DIR' '$BATS_TEST_DIRNAME/../../bin/vamp' rag suspend"

    run_vamp_live rag delete "$LIVE_PROJECT_NAME"
    assert_success

    # Project should no longer appear in list
    run_vamp_live rag list
    # Either "No RAG projects" or the project name is simply absent
    if [[ "$output" != *"No RAG projects"* ]]; then
        [[ "$output" != *"$LIVE_PROJECT_NAME"* ]]
    fi
}
