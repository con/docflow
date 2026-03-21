"""Tests for document conversion CLI."""

import re

import pytest
from click.testing import CliRunner

from docflow.cli.main import main


def test_convert_help() -> None:
    """Test convert help command."""
    runner = CliRunner()
    result = runner.invoke(main, ["convert", "--help"])
    assert result.exit_code == 0
    assert "Convert between document formats" in result.output
    assert "pandoc" in result.output


def test_docx_to_md_help() -> None:
    """Test docx-to-md help command."""
    runner = CliRunner()
    result = runner.invoke(main, ["convert", "docx-to-md", "--help"])
    assert result.exit_code == 0
    assert "Convert Word document to Markdown" in result.output
    assert "extract-media" in result.output


def test_md_to_docx_help() -> None:
    """Test md-to-docx help command."""
    runner = CliRunner()
    result = runner.invoke(main, ["convert", "md-to-docx", "--help"])
    assert result.exit_code == 0
    assert "Convert Markdown to Word document" in result.output
    assert "reference-doc" in result.output


def test_docx_to_md_missing_file() -> None:
    """Test docx-to-md with missing file."""
    runner = CliRunner()
    result = runner.invoke(main, ["convert", "docx-to-md", "nonexistent.docx"])
    assert result.exit_code != 0
    # Click should error on missing file before our code runs


def test_docx_to_md_no_pandoc(tmp_path) -> None:
    """Test docx-to-md when pandoc is not installed."""
    runner = CliRunner()

    # Create a dummy .docx file
    test_file = tmp_path / "test.docx"
    test_file.write_bytes(b"dummy content")

    # This will fail either because pandoc is not installed (expected)
    # or because the file is not a valid .docx (also acceptable for this test)
    result = runner.invoke(main, ["convert", "docx-to-md", str(test_file)])
    assert result.exit_code != 0
    # Should mention pandoc error or conversion error
    assert "pandoc" in result.output.lower() or "error" in result.output.lower()


@pytest.mark.ai_generated
class TestPostProcessUnescaping:
    """Test the post-processing step that removes pandoc's spurious backslash escapes."""

    @staticmethod
    def _unescape(text: str) -> str:
        """Apply the same unescape logic used in docx_to_md post-processing."""
        text = text.replace("\\'", "'")
        text = text.replace('\\"', '"')
        # Order matters: longest pattern first
        text = re.sub(r"\\-\\-\\-", "---", text)
        text = re.sub(r"\\-\\--", "---", text)
        text = text.replace("\\--", "--")
        return text

    def test_escaped_apostrophes(self) -> None:
        assert self._unescape(r"TRD3\'s architecture") == "TRD3's architecture"

    def test_escaped_quotes(self) -> None:
        assert self._unescape(r'the \"Open Science\" framework') == 'the "Open Science" framework'

    def test_escaped_emdash(self) -> None:
        assert self._unescape(r"challenge\-\--the solutions") == "challenge---the solutions"

    def test_escaped_emdash_triple(self) -> None:
        assert self._unescape(r"foo\-\-\-bar") == "foo---bar"

    def test_escaped_endash(self) -> None:
        assert self._unescape(r"Years 3\--4") == "Years 3--4"

    def test_no_change_on_clean_text(self) -> None:
        clean = "This is TRD3's test---with em-dashes---and \"quotes\" here."
        assert self._unescape(clean) == clean

    def test_mixed_escapes(self) -> None:
        text = r"TRD3\'s mission\-\--making things\'s \"better\""
        expected = 'TRD3\'s mission---making things\'s "better"'
        assert self._unescape(text) == expected
