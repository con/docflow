"""Tests for project initialization."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from docflow.cli.main import main


def test_init_help() -> None:
    """Test init help command."""
    runner = CliRunner()
    result = runner.invoke(main, ["init", "--help"])
    assert result.exit_code == 0
    assert "Initialize docflow project" in result.output
    assert "Makefile" in result.output


def test_init_minimal(tmp_path) -> None:
    """Test minimal init with just project name."""
    runner = CliRunner()
    # Simulate already-existing git repo so datalad is skipped
    (tmp_path / ".git").mkdir()

    result = runner.invoke(
        main, ["init", "--name", "Test Project", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "Project initialized successfully" in result.output

    # Check created files
    config_file = tmp_path / ".docflow" / "config.yaml"
    makefile = tmp_path / "Makefile"
    gitignore = tmp_path / ".gitignore"

    assert config_file.exists()
    assert makefile.exists()
    assert gitignore.exists()

    # Check config content
    config_content = config_file.read_text()
    assert 'name: "Test Project"' in config_content
    assert "extract:" in config_content

    # Check Makefile content
    makefile_content = makefile.read_text()
    assert "Test Project workflow" in makefile_content
    assert "docflow convert" in makefile_content
    assert "docflow extract" in makefile_content

    # Check .gitignore content
    gitignore_content = gitignore.read_text()
    assert ".snakemake/" in gitignore_content
    assert "gdrive/" in gitignore_content
    assert "converted/" in gitignore_content
    assert ".docflow/cache/" in gitignore_content


@pytest.mark.ai_generated
def test_init_creates_gitignore(tmp_path) -> None:
    """Test that init creates .gitignore with expected entries."""
    (tmp_path / ".git").mkdir()
    runner = CliRunner()
    result = runner.invoke(
        main, ["init", "--name", "Test", str(tmp_path)]
    )

    assert result.exit_code == 0
    gitignore = tmp_path / ".gitignore"
    assert gitignore.exists()
    content = gitignore.read_text()
    # Key entries for docflow workflow
    assert ".snakemake/" in content
    assert "*.done" in content
    assert "gdrive/" in content
    assert "converted/" in content
    assert ".docflow/cache/" in content
    # Common junk
    assert "__pycache__/" in content
    assert ".DS_Store" in content


@pytest.mark.ai_generated
def test_init_skips_gitignore_if_exists(tmp_path) -> None:
    """Test that init does not overwrite an existing .gitignore."""
    (tmp_path / ".git").mkdir()
    existing = "# my custom gitignore\nmy_special_file\n"
    (tmp_path / ".gitignore").write_text(existing)

    runner = CliRunner()
    runner.invoke(main, ["init", "--name", "Test", str(tmp_path)])

    # Should not have been overwritten
    assert (tmp_path / ".gitignore").read_text() == existing


@pytest.mark.ai_generated
def test_init_runs_datalad_when_no_git(tmp_path) -> None:
    """Test that datalad create is called when .git does not exist."""
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        runner = CliRunner()
        result = runner.invoke(
            main, ["init", "--name", "Test", str(tmp_path)]
        )

    assert result.exit_code == 0
    mock_run.assert_called_once_with(
        ["datalad", "create", "-c", "text2git", str(tmp_path)],
        check=True,
    )
    assert "datalad dataset" in result.output


@pytest.mark.ai_generated
def test_init_skips_datalad_when_git_exists(tmp_path) -> None:
    """Test that datalad create is skipped when .git already exists."""
    (tmp_path / ".git").mkdir()

    with patch("subprocess.run") as mock_run:
        runner = CliRunner()
        runner.invoke(main, ["init", "--name", "Test", str(tmp_path)])

    mock_run.assert_not_called()


@pytest.mark.ai_generated
def test_init_handles_missing_datalad(tmp_path) -> None:
    """Test that init continues gracefully when datalad is not installed."""
    with patch("subprocess.run", side_effect=FileNotFoundError):
        runner = CliRunner()
        result = runner.invoke(
            main, ["init", "--name", "Test", str(tmp_path)]
        )

    # Should not crash - just warn
    assert result.exit_code == 0
    assert "datalad not found" in result.output
    # Config should still be created
    assert (tmp_path / ".docflow" / "config.yaml").exists()


def test_init_with_gdrive(tmp_path) -> None:
    """Test init with Google Drive configuration."""
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "init",
            "--name",
            "My Paper",
            "--gdrive-remote",
            "gdrive:MyFolder/",
            "--gdrive-local",
            "docs/",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0

    # Check config
    config_file = tmp_path / ".docflow" / "config.yaml"
    config_content = config_file.read_text()
    assert "gdrive:MyFolder/" in config_content
    assert 'local_path: "docs/"' in config_content

    # Check Makefile
    makefile = tmp_path / "Makefile"
    makefile_content = makefile.read_text()
    assert "GDRIVE_REMOTE := gdrive:MyFolder/" in makefile_content
    assert "GDRIVE_LOCAL := docs/" in makefile_content


def test_init_with_zotero(tmp_path) -> None:
    """Test init with Zotero configuration."""
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "init",
            "--name",
            "Grant",
            "--zotero-group-id",
            "12345",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0

    # Check config
    config_file = tmp_path / ".docflow" / "config.yaml"
    config_content = config_file.read_text()
    assert 'group_id: "12345"' in config_content
    assert "ZOTERO_API_KEY" in config_content


def test_init_no_makefile(tmp_path) -> None:
    """Test init without Makefile generation."""
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["init", "--name", "Test", "--no-makefile", str(tmp_path)],
    )

    assert result.exit_code == 0

    # Config should exist
    config_file = tmp_path / ".docflow" / "config.yaml"
    assert config_file.exists()

    # Makefile should NOT exist
    makefile = tmp_path / "Makefile"
    assert not makefile.exists()


def test_init_requires_name() -> None:
    """Test that init requires --name option."""
    runner = CliRunner()
    result = runner.invoke(main, ["init"])

    assert result.exit_code != 0
    assert "Missing option '--name'" in result.output


@pytest.mark.ai_generated
def test_init_makefile_has_refs_bib_target(tmp_path) -> None:
    """`docflow init` writes a Makefile with a working refs.bib target."""
    runner = CliRunner()
    (tmp_path / ".git").mkdir()  # skip datalad create

    result = runner.invoke(
        main, ["init", "--name", "T", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output

    makefile_content = (tmp_path / "Makefile").read_text()
    assert "refs.bib:" in makefile_content
    assert "bib: refs.bib" in makefile_content
    assert 'docflow zotero export --output "$@"' in makefile_content
    # `bib` is part of the top-level `all:` recipe
    all_lines = [
        line for line in makefile_content.splitlines()
        if line.startswith("all:")
    ]
    assert all_lines, "Missing `all:` recipe in generated Makefile"
    assert " bib" in all_lines[0], f"`bib` missing from `all:` recipe: {all_lines[0]!r}"


@pytest.mark.ai_generated
def test_init_makefile_refs_bib_included_without_zotero_group(tmp_path) -> None:
    """The refs.bib target is unconditional — env-var-guarded at runtime."""
    runner = CliRunner()
    (tmp_path / ".git").mkdir()

    # No --zotero-group-id passed
    result = runner.invoke(
        main, ["init", "--name", "T", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output

    makefile_content = (tmp_path / "Makefile").read_text()
    assert "refs.bib:" in makefile_content
    # And it's env-var-guarded, so missing key produces an actionable error
    assert 'ZOTERO_API_KEY' in makefile_content
