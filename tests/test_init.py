"""Tests for project initialization."""

from pathlib import Path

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
    result = runner.invoke(
        main, ["init", "--name", "Test Project", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "Project initialized successfully" in result.output

    # Check created files
    config_file = tmp_path / ".docflow" / "config.yaml"
    makefile = tmp_path / "Makefile"

    assert config_file.exists()
    assert makefile.exists()

    # Check config content
    config_content = config_file.read_text()
    assert 'name: "Test Project"' in config_content
    assert "extract:" in config_content

    # Check Makefile content
    makefile_content = makefile.read_text()
    assert "Test Project workflow" in makefile_content
    assert "docflow convert" in makefile_content
    assert "docflow extract" in makefile_content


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
