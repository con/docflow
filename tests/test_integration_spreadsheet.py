"""Integration tests for spreadsheet workflow with other docflow features."""

import json
from pathlib import Path

import pytest

from docflow.config.loader import load_config
from docflow.convert.spreadsheet import convert_spreadsheet
from docflow.extract.citations import CitationType


@pytest.mark.ai_generated
def test_spreadsheet_citations_format_compatible_with_zotero(tmp_path: Path) -> None:
    """Test that spreadsheet citations work with Zotero format expectations."""
    # Use test fixture
    fixtures_dir = Path(__file__).parent / "fixtures" / "spreadsheets"
    input_path = fixtures_dir / "with_citations.xlsx"
    output_path = tmp_path / "output.tsv"

    # Convert and extract citations
    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
    )

    # Verify citations have required structure for Zotero
    assert len(result.citations) > 0

    for citation in result.citations:
        # Each citation should have type, value, normalized
        assert isinstance(citation.type, CitationType)
        assert isinstance(citation.value, str)
        assert len(citation.value) > 0

        # Context should be populated
        assert citation.context
        assert "Row" in citation.context

        # Should serialize to dict properly (for JSON export)
        citation_dict = citation.to_dict()
        assert "type" in citation_dict
        assert "value" in citation_dict
        assert "normalized" in citation_dict
        assert "context" in citation_dict


@pytest.mark.ai_generated
def test_spreadsheet_config_integration(tmp_path: Path) -> None:
    """Test that spreadsheet config integrates with docflow config system."""
    config_path = tmp_path / ".docflow" / "config.yaml"
    config_path.parent.mkdir(parents=True)

    # Create config with spreadsheet settings
    config_content = """
project:
  name: Test Project

convert:
  output_dir: converted/
  spreadsheets:
    output_format: tsv
    citation_columns:
      - publication_url
      - doi
      - pmid
"""
    config_path.write_text(config_content)

    # Load and validate config
    config = load_config(config_path)

    assert config.convert.output_dir == "converted/"
    assert config.convert.spreadsheets.output_format == "tsv"
    assert "publication_url" in config.convert.spreadsheets.citation_columns
    assert "doi" in config.convert.spreadsheets.citation_columns


@pytest.mark.ai_generated
def test_spreadsheet_tsv_and_docx_md_in_same_project(tmp_path: Path) -> None:
    """Test that spreadsheet (.xlsx → .tsv) and docx (.docx → .md) work together."""
    config_path = tmp_path / ".docflow" / "config.yaml"
    config_path.parent.mkdir(parents=True)

    # Create config supporting both workflows
    config_content = """
project:
  name: Mixed Content Project

sync:
  google_drive:
    enabled: true
    remote: "gdrive:My Project/"
    local_path: "gdrive/"
    patterns:
      - "*.docx"
      - "*.xlsx"
      - "!~$*"

convert:
  output_dir: converted/
  spreadsheets:
    output_format: tsv
    citation_columns:
      - publication_url
"""
    config_path.write_text(config_content)

    # Load config
    config = load_config(config_path)

    # Verify both file types are in sync patterns
    assert "*.docx" in config.sync.google_drive.patterns
    assert "*.xlsx" in config.sync.google_drive.patterns

    # Verify convert settings
    assert config.convert.output_dir == "converted/"


@pytest.mark.ai_generated
def test_spreadsheet_citations_json_structure(tmp_path: Path) -> None:
    """Test that citation JSON output has expected structure for downstream use."""
    fixtures_dir = Path(__file__).parent / "fixtures" / "spreadsheets"
    input_path = fixtures_dir / "with_citations.xlsx"
    output_path = tmp_path / "output.tsv"

    # Convert
    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
    )

    # Save citations JSON (as CLI would do)
    citations_path = tmp_path / "output_citations.json"
    citations_data = {
        "source_file": str(input_path),
        "citations": [c.to_dict() for c in result.citations],
    }
    citations_path.write_text(json.dumps(citations_data, indent=2))

    # Reload and verify structure
    reloaded = json.loads(citations_path.read_text())

    assert "source_file" in reloaded
    assert "citations" in reloaded
    assert isinstance(reloaded["citations"], list)

    # Verify each citation has required fields
    for citation in reloaded["citations"]:
        assert "type" in citation
        assert "value" in citation
        assert "normalized" in citation
        assert "context" in citation

        # Type should be a string (not enum)
        assert isinstance(citation["type"], str)


@pytest.mark.ai_generated
def test_spreadsheet_empty_columns_dont_break_workflow(tmp_path: Path) -> None:
    """Test that spreadsheets with empty citation columns work correctly."""
    fixtures_dir = Path(__file__).parent / "fixtures" / "spreadsheets"
    input_path = fixtures_dir / "simple.xlsx"  # No citations
    output_path = tmp_path / "output.tsv"

    # Should not error even though no citations found
    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
        citation_columns=["publication_url", "doi"],  # These columns don't exist
    )

    # Should succeed with no citations
    assert result.citations == []
    assert output_path.exists()

    # TSV should still have data
    content = output_path.read_text()
    assert "name" in content  # Header
    assert "Item 1" in content  # Data


@pytest.mark.ai_generated
def test_converted_directory_isolation(tmp_path: Path) -> None:
    """Test that converted/ directory keeps gdrive/ clean as required."""
    # Simulate project structure
    gdrive_dir = tmp_path / "gdrive"
    gdrive_dir.mkdir()

    fixtures_dir = Path(__file__).parent / "fixtures" / "spreadsheets"
    input_file = gdrive_dir / "test.xlsx"

    # Copy fixture to gdrive/
    import shutil
    shutil.copy(fixtures_dir / "with_citations.xlsx", input_file)

    # Convert with output to converted/
    converted_dir = tmp_path / "converted"
    output_path = converted_dir / "test.tsv"
    converted_dir.mkdir()

    result = convert_spreadsheet(
        input_path=input_file,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
    )

    # Save citations JSON (as CLI does)
    if result.citations:
        citations_path = output_path.with_name(f"{output_path.stem}_citations.json")
        citations_data = {
            "source_file": str(input_file),
            "citations": [c.to_dict() for c in result.citations],
        }
        citations_path.write_text(json.dumps(citations_data, indent=2))

    # Verify gdrive/ is clean (only original file)
    gdrive_files = list(gdrive_dir.iterdir())
    assert len(gdrive_files) == 1
    assert gdrive_files[0].name == "test.xlsx"

    # Verify converted/ has outputs
    converted_files = list(converted_dir.iterdir())
    assert len(converted_files) == 2  # TSV + citations JSON
    assert (converted_dir / "test.tsv").exists()
    assert (converted_dir / "test_citations.json").exists()
