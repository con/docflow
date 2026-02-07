"""Tests for Makefile sync target handling files and directories."""

import re
from pathlib import Path

import pytest


@pytest.mark.ai_generated
def test_makefile_sync_uses_rclone_sync() -> None:
    """Test that sync target uses rclone sync command."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Find sync target
    sync_match = re.search(r'^sync:.*?(?=^\w+:|\Z)', content, re.MULTILINE | re.DOTALL)
    assert sync_match, "Could not find sync target in Makefile"

    sync_content = sync_match.group(0)

    # Should use rclone sync (works for both files and directories)
    assert "rclone sync" in sync_content, "Missing rclone sync command"
    assert "--drive-shared-with-me" in sync_content, "Missing --drive-shared-with-me flag"


@pytest.mark.ai_generated
def test_makefile_documents_file_and_directory_sync() -> None:
    """Test that Makefile template documents file and directory configuration."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Check for configuration documentation
    assert "GDRIVE_REMOTE" in content

    # Should mention both file and directory cases in header comment
    lines = content.split('\n')
    config_section = '\n'.join(lines[:20])  # First 20 lines should have config docs

    assert "file" in config_section.lower(), "Missing documentation about single file sync"
    assert "directory" in config_section.lower() or "folder" in config_section.lower(), "Missing documentation about directory sync"

    # Should mention trailing / convention for directories
    assert "trailing" in config_section.lower() or "/" in config_section, "Missing trailing / documentation"


@pytest.mark.ai_generated
def test_makefile_sync_is_simple() -> None:
    """Test that sync target uses simple rclone sync (not complex if/else logic)."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Find sync target
    sync_match = re.search(r'^sync:.*?(?=^\w+:|\Z)', content, re.MULTILINE | re.DOTALL)
    assert sync_match, "Could not find sync target in Makefile"

    sync_content = sync_match.group(0)

    # Should NOT have complex if/else logic for file detection
    assert "if echo" not in sync_content, "Sync target should not have file detection logic"
    assert "grep -q" not in sync_content, "Sync target should not have grep-based detection"

    # Should have exactly one rclone command (simple and clean)
    rclone_count = sync_content.count("rclone sync")
    assert rclone_count == 1, f"Should have exactly 1 rclone sync command, found {rclone_count}"


@pytest.mark.ai_generated
def test_makefile_quotes_sync_variables() -> None:
    """Test that sync commands properly quote variables."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Find sync target
    sync_match = re.search(r'^sync:.*?(?=^\w+:|\Z)', content, re.MULTILINE | re.DOTALL)
    assert sync_match, "Could not find sync target in Makefile"

    sync_content = sync_match.group(0)

    # rclone command should quote GDRIVE_REMOTE and GDRIVE_LOCAL
    assert '"$(GDRIVE_REMOTE)"' in sync_content, "GDRIVE_REMOTE not quoted in sync"
    assert '"$(GDRIVE_LOCAL)"' in sync_content, "GDRIVE_LOCAL not quoted in sync"
