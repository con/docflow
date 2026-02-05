"""Tests for CLI interface."""

import pytest
from click.testing import CliRunner

from docflow.cli.main import main


@pytest.fixture
def cli_runner() -> CliRunner:
    """Create a Click CLI runner."""
    return CliRunner()


def test_cli_help(cli_runner: CliRunner) -> None:
    """Test that CLI help works."""
    result = cli_runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "docflow" in result.output.lower()
    assert "Scholarly document workflow" in result.output


def test_cli_version(cli_runner: CliRunner) -> None:
    """Test that version command works."""
    result = cli_runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_extract_help(cli_runner: CliRunner) -> None:
    """Test extract subcommand help."""
    result = cli_runner.invoke(main, ["extract", "--help"])
    assert result.exit_code == 0
    assert "extract" in result.output.lower()


def test_zotero_help(cli_runner: CliRunner) -> None:
    """Test zotero subcommand help."""
    result = cli_runner.invoke(main, ["zotero", "--help"])
    assert result.exit_code == 0
    assert "zotero" in result.output.lower()


def test_init_help(cli_runner: CliRunner) -> None:
    """Test init command help."""
    result = cli_runner.invoke(main, ["init", "--help"])
    assert result.exit_code == 0
    assert "init" in result.output.lower()
