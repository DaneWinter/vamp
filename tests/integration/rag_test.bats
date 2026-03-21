#!/usr/bin/env bats
#
# Integration tests for vamp rag CLI subcommands
#
# These tests verify CLI behavior that does not require a running RAGFlow instance.
# Tests run via: bats tests/integration/rag_test.bats
#

load '../helpers/test_helper'

setup() {
    # Create isolated temp home and project dirs
    TEST_DIR="$BATS_TMPDIR/rag-test-$$"
    export TEST_HOME="$TEST_DIR/home"
    export TEST_PROJECT="$TEST_DIR/project"

    mkdir -p "$TEST_HOME/.config/vamp/ragflow"
    mkdir -p "$TEST_PROJECT/.vamp"

    # Override HOME so vamp uses our test config dir
    export HOME="$TEST_HOME"

    # VAMP_DIR must be set so rag functions use the right path
    export VAMP_DIR="$TEST_PROJECT/.vamp"
}

teardown() {
    rm -rf "$TEST_DIR"
}

# ============================================
# rag help
# ============================================

@test "rag help shows all commands" {
    run_vamp rag help
    assert_success
    assert_output --partial "setup"
    assert_output --partial "init"
    assert_output --partial "freeze"
    assert_output --partial "close"
    assert_output --partial "suspend"
    assert_output --partial "resume"
    assert_output --partial "list"
    assert_output --partial "status"
}

@test "rag help output has USAGE section" {
    run_vamp rag help
    assert_success
    assert_output --partial "USAGE"
}

@test "rag help output has LIFECYCLE section" {
    run_vamp rag help
    assert_success
    assert_output --partial "LIFECYCLE"
}

@test "rag help output has EXAMPLES section" {
    run_vamp rag help
    assert_success
    assert_output --partial "EXAMPLES"
}

# ============================================
# rag list
# ============================================

@test "rag list with empty registry shows message" {
    # No projects.json exists
    run_vamp rag list
    assert_success
    assert_output --partial "No RAG projects"
}

@test "rag list with empty projects array shows message" {
    echo '{"projects":[]}' > "$TEST_HOME/.config/vamp/ragflow/projects.json"
    run_vamp rag list
    assert_success
    assert_output --partial "No RAG projects"
}

@test "rag list with projects shows formatted output" {
    cat > "$TEST_HOME/.config/vamp/ragflow/projects.json" << 'EOF'
{
  "projects": [
    {"name": "myproject", "status": "active", "doc_count": 5, "size_mb": 12},
    {"name": "oldproject", "status": "suspended", "doc_count": 3, "size_mb": 7}
  ]
}
EOF
    run_vamp rag list
    assert_success
    assert_output --partial "myproject"
    assert_output --partial "oldproject"
}

# ============================================
# rag up without setup
# ============================================

@test "rag up without setup shows error" {
    # No compose file exists (fresh TEST_HOME)
    run_vamp rag up
    assert_failure
    assert_output --partial "RAGFlow not set up"
}

# ============================================
# rag nuke safety
# ============================================

@test "rag nuke without --confirm shows safety message" {
    run_vamp rag nuke
    assert_failure
    assert_output --partial "delete"
}

@test "rag nuke --confirm without compose file shows error" {
    run_vamp rag nuke --confirm
    assert_failure
    assert_output --partial "not set up"
}

# ============================================
# rag init argument validation
# ============================================

@test "rag init without name shows error" {
    run_vamp rag init
    assert_failure
    assert_output --partial "Usage"
}

# ============================================
# rag status
# ============================================

@test "rag status with no active project" {
    run_vamp rag status
    # May succeed or fail depending on health check, but output should mention no active project
    assert_output --partial "No active RAG project"
}

@test "rag status with rag-active file shows project name" {
    # Write rag-active in the project's .vamp dir, then run vamp from there
    echo '{"name":"testproject","dataset_id":"abc123"}' > "$TEST_PROJECT/.vamp/rag-active"
    # cd into project dir so VAMP_DIR=".vamp" resolves correctly
    run bash -c "cd '$TEST_PROJECT' && '$VAMP_BIN' rag status"
    assert_output --partial "testproject"
}

# ============================================
# update_rag_data writes valid JSON
# ============================================

@test "update_rag_data writes valid JSON" {
    # Call update_rag_data by sourcing vamp in a subshell, passing TEST_PROJECT
    run bash -c "
        source '$VAMP_BIN'
        update_rag_data '$TEST_PROJECT'
    "
    # update_rag_data doesn't print anything on success, just write the file
    local rag_file="$TEST_PROJECT/.vamp/rag.json"
    assert_file_exists "$rag_file"

    # Verify it's valid JSON
    run jq '.' "$rag_file"
    assert_success

    # Verify expected top-level keys are present
    run jq -e '.schema_version' "$rag_file"
    assert_success

    run jq -e 'has("ragflow_healthy")' "$rag_file"
    assert_success

    run jq -e '.updated_at' "$rag_file"
    assert_success
}
