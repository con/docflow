"""Tests for Makefile sync target handling files vs directories."""

import re
from pathlib import Path

import pytest


@pytest.mark.ai_generated
def test_makefile_detects_file_extensions() -> None:
    """Test that sync target detects files by extension."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Check that the sync target has file detection logic
    assert r'\.(docx|xlsx|xlsm|doc|xls)' in content, "Missing file extension detection regex"
    assert "rclone copy" in content, "Missing rclone copy command for files"
    assert "rclone sync" in content, "Missing rclone sync command for directories"


@pytest.mark.ai_generated
def test_makefile_explains_file_vs_directory_sync() -> None:
    """Test that Makefile template documents file vs directory configuration."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Check for configuration documentation
    assert "GDRIVE_REMOTE" in content
    assert "directory" in content.lower() or "folder" in content.lower()

    # Should mention both file and directory cases
    lines = content.split('\n')
    config_section = '\n'.join(lines[:20])  # First 20 lines should have config docs

    assert "file" in config_section.lower(), "Missing documentation about single file sync"


@pytest.mark.ai_generated
def test_makefile_sync_logic_order() -> None:
    """Test that file detection comes before directory sync."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Find sync target
    sync_match = re.search(r'^sync:.*?(?=^\w+:|\Z)', content, re.MULTILINE | re.DOTALL)
    assert sync_match, "Could not find sync target in Makefile"

    sync_content = sync_match.group(0)

    # Check that grep for extensions comes before rclone commands
    grep_pos = sync_content.find('grep')
    copy_pos = sync_content.find('rclone copy')
    sync_pos = sync_content.find('rclone sync')

    assert grep_pos > 0, "Missing grep for file detection"
    assert copy_pos > 0, "Missing rclone copy command"
    assert sync_pos > 0, "Missing rclone sync command"

    # grep should come first (in the if statement)
    assert grep_pos < copy_pos, "File detection should come before rclone copy"
    assert grep_pos < sync_pos, "File detection should come before rclone sync"

    # copy should be in 'then' branch, sync in 'else' branch
    then_pos = sync_content.find('then')
    else_pos = sync_content.find('else')

    assert then_pos < copy_pos < else_pos, "rclone copy should be in 'then' branch"
    assert else_pos < sync_pos, "rclone sync should be in 'else' branch"


@pytest.mark.ai_generated
def test_makefile_quotes_sync_variables() -> None:
    """Test that sync commands properly quote variables."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Find sync target
    sync_match = re.search(r'^sync:.*?(?=^\w+:|\Z)', content, re.MULTILINE | re.DOTALL)
    assert sync_match, "Could not find sync target in Makefile"

    sync_content = sync_match.group(0)

    # Both rclone commands should quote GDRIVE_REMOTE and GDRIVE_LOCAL
    assert '"$(GDRIVE_REMOTE)"' in sync_content, "GDRIVE_REMOTE not quoted in sync"
    assert '"$(GDRIVE_LOCAL)"' in sync_content, "GDRIVE_LOCAL not quoted in sync"

    # Count occurrences - should appear in both if/else branches
    remote_quotes = sync_content.count('"$(GDRIVE_REMOTE)"')
    local_quotes = sync_content.count('"$(GDRIVE_LOCAL)"')

    assert remote_quotes >= 2, f"GDRIVE_REMOTE should be quoted in both branches, found {remote_quotes}"
    assert local_quotes >= 2, f"GDRIVE_LOCAL should be quoted in both branches, found {local_quotes}"
