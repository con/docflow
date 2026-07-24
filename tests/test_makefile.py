"""Tests for Makefile template generation and shell command safety."""

import subprocess
from pathlib import Path

import pytest


@pytest.mark.ai_generated
def test_makefile_shell_commands_pass_shellcheck() -> None:
    """Test that Makefile shell commands pass shellcheck validation."""
    test_script = Path(__file__).parent / "test_makefile_shell.sh"
    assert test_script.exists(), "test_makefile_shell.sh not found"

    result = subprocess.run(
        ["bash", str(test_script)],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, f"Shellcheck validation failed:\n{result.stdout}\n{result.stderr}"
    assert "✓ All shell commands pass shellcheck validation" in result.stdout


@pytest.mark.ai_generated
def test_makefile_template_quotes_variables() -> None:
    """Test that Makefile template properly quotes variables in shell commands."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Check that critical variables are quoted
    assert '"$(GDRIVE_REMOTE)"' in content, "GDRIVE_REMOTE not quoted in Makefile template"
    assert '"$(GDRIVE_LOCAL)"' in content, "GDRIVE_LOCAL not quoted in Makefile template"

    # Check for the warning comment about spaces
    assert "pattern rules" in content.lower(), "Missing warning about pattern rule limitations"
    assert "spaces" in content.lower(), "Missing warning about spaces in filenames"


@pytest.mark.ai_generated
def test_makefile_template_has_shellcheck_safe_commands() -> None:
    """Test that Makefile template uses shellcheck-safe command patterns."""
    template_path = Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    content = template_path.read_text()

    # Check for common shellcheck issues that should NOT be present

    # Should NOT have unquoted $@ or $< (automatic variables should be quoted)
    # Note: $@ and $< in echo statements are OK, but in actual commands should be quoted
    lines = content.split('\n')
    for i, line in enumerate(lines, 1):
        if line.strip().startswith('#'):
            continue  # Skip comments
        if 'docflow' in line or 'mv' in line or 'rclone' in line:
            # These are actual commands that should have quoted arguments
            if ' $<' in line and '"$<"' not in line:
                pytest.fail(f"Line {i}: Unquoted $< in command: {line}")
            if ' $@' in line and '"$@"' not in line and 'echo' not in line:
                pytest.fail(f"Line {i}: Unquoted $@ in command: {line}")

    # Should use 'if [ -z "$VAR" ]' not 'if [ -z $VAR ]'
    if '[ -z $$' in content and '[ -z "$$' not in content:
        pytest.fail("Environment variable check should quote variables: [ -z \"$$VAR\" ]")


@pytest.mark.ai_generated
def test_makefile_template_has_bib_target() -> None:
    """The generated Makefile exposes `refs.bib` (issue #2)."""
    template_path = (
        Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    )
    content = template_path.read_text()

    # The bib target and its refs.bib rule
    assert "refs.bib:" in content, "Missing refs.bib target"
    assert "bib: refs.bib" in content, "Missing bib alias for refs.bib"
    assert 'docflow zotero export --output "$@"' in content, (
        "refs.bib target should call `docflow zotero export --output \"$@\"`"
    )
    # Guarded by the same env-var check as zotero-check / zotero-push
    assert content.count('[ -z "$$ZOTERO_API_KEY" ]') >= 3, (
        "Expected ZOTERO_API_KEY guard on zotero-check, zotero-push, and refs.bib"
    )
    # help/phony declarations updated
    assert ".PHONY:" in content and " bib " in content.split(".PHONY:")[1].split("\n")[0], (
        "bib should appear in .PHONY declarations"
    )
    # bib is part of the top-level `all:` recipe
    all_line = next(
        line for line in content.splitlines() if line.startswith("all:")
    )
    assert " bib" in all_line, f"`bib` missing from `all:` recipe: {all_line!r}"


@pytest.mark.ai_generated
def test_makefile_template_has_bibs_targets() -> None:
    """Generated Makefile exposes `bibs` and `bibs-list` targets (per-collection)."""
    template_path = (
        Path(__file__).parent.parent / "docflow" / "templates" / "Makefile.template"
    )
    content = template_path.read_text()

    assert "\nbibs:\n" in content, "Missing `bibs:` target"
    assert "\nbibs-list:\n" in content, "Missing `bibs-list:` target"
    assert "docflow zotero export-collections" in content
    assert "docflow zotero list-collections" in content
    # Neither should be a prerequisite of `all:` (rate-limit concern)
    all_line = next(
        line for line in content.splitlines() if line.startswith("all:")
    )
    assert " bibs" not in all_line, (
        f"`bibs` should not be in `all:` recipe: {all_line!r}"
    )
    # And they're in .PHONY
    phony_line = next(
        line for line in content.splitlines() if line.startswith(".PHONY:")
    )
    assert " bibs " in phony_line and " bibs-list " in phony_line
