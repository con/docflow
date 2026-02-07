"""Tests for spreadsheet conversion and citation extraction."""

import json
from pathlib import Path

import pytest

from docflow.convert.spreadsheet import (
    SpreadsheetData,
    convert_spreadsheet,
    extract_citations_from_spreadsheet,
    read_spreadsheet,
)
from docflow.extract.citations import CitationType

# Test fixtures directory
FIXTURES_DIR = Path(__file__).parent / "fixtures" / "spreadsheets"


@pytest.mark.ai_generated
def test_read_simple_spreadsheet() -> None:
    """Test reading a simple spreadsheet without citations."""
    path = FIXTURES_DIR / "simple.xlsx"
    data = read_spreadsheet(path)

    assert data.source_file == "simple.xlsx"
    assert data.headers == ["name", "value", "notes"]
    assert len(data.data) == 3

    # Check first row
    assert data.data[0]["name"] == "Item 1"
    assert data.data[0]["value"] == "100"
    assert data.data[0]["notes"] == "First item"


@pytest.mark.ai_generated
def test_read_spreadsheet_with_citations() -> None:
    """Test reading spreadsheet that contains citations."""
    path = FIXTURES_DIR / "with_citations.xlsx"
    data = read_spreadsheet(path)

    assert data.source_file == "with_citations.xlsx"
    assert data.headers == ["title", "publication_url", "year", "notes"]
    assert len(data.data) == 5

    # Check citation row
    assert data.data[0]["title"] == "DANDI Archive"
    assert "doi.org/10.1038/s41597-022-01896-6" in data.data[0]["publication_url"]


@pytest.mark.ai_generated
def test_read_empty_spreadsheet() -> None:
    """Test reading an empty spreadsheet."""
    path = FIXTURES_DIR / "empty.xlsx"
    data = read_spreadsheet(path)

    assert data.source_file == "empty.xlsx"
    assert len(data.data) == 0


@pytest.mark.ai_generated
def test_spreadsheet_to_tsv(tmp_path: Path) -> None:
    """Test TSV output format."""
    path = FIXTURES_DIR / "simple.xlsx"
    data = read_spreadsheet(path)

    output_path = tmp_path / "output.tsv"
    data.to_tsv(output_path)

    assert output_path.exists()

    # Read back and verify format
    content = output_path.read_text()
    lines = content.strip().split("\n")

    assert lines[0] == "name\tvalue\tnotes"
    assert lines[1] == "Item 1\t100\tFirst item"
    assert len(lines) == 4  # header + 3 data rows


@pytest.mark.ai_generated
def test_spreadsheet_to_csv(tmp_path: Path) -> None:
    """Test CSV output format."""
    path = FIXTURES_DIR / "simple.xlsx"
    data = read_spreadsheet(path)

    output_path = tmp_path / "output.csv"
    data.to_csv(output_path)

    assert output_path.exists()

    # Read back and verify format
    content = output_path.read_text()
    lines = content.strip().split("\n")

    assert lines[0] == "name,value,notes"
    assert lines[1] == "Item 1,100,First item"


@pytest.mark.ai_generated
def test_spreadsheet_to_dict() -> None:
    """Test dictionary serialization."""
    path = FIXTURES_DIR / "simple.xlsx"
    data = read_spreadsheet(path)

    result = data.to_dict()

    assert result["source_file"] == "simple.xlsx"
    assert result["headers"] == ["name", "value", "notes"]
    assert len(result["data"]) == 3
    assert result["citations"] == []


@pytest.mark.ai_generated
def test_extract_citations_single_column() -> None:
    """Test extracting citations from a single publication_url column."""
    path = FIXTURES_DIR / "with_citations.xlsx"
    data = read_spreadsheet(path)

    citations = extract_citations_from_spreadsheet(data, ["publication_url"])

    # Should find citations in publication_url column
    assert len(citations) > 0

    # Check DOI citation (first citation is a regular DOI)
    doi_citations = [c for c in citations if c.type == CitationType.DOI]
    assert len(doi_citations) >= 1
    assert any("10.1038/s41597-022-01896-6" in c.value for c in doi_citations)

    # Check that context includes row and column info
    assert any("Row" in c.context and "publication_url" in c.context for c in citations)


@pytest.mark.ai_generated
def test_extract_citations_multiple_columns() -> None:
    """Test extracting citations from multiple columns."""
    path = FIXTURES_DIR / "multicolumn_citations.xlsx"
    data = read_spreadsheet(path)

    citations = extract_citations_from_spreadsheet(data, ["doi", "url", "pmid"])

    # Should find citations from different columns
    assert len(citations) > 0

    # Check different types (DOI + BIORXIV are both DOI-like)
    doi_citations = [
        c
        for c in citations
        if c.type in (CitationType.DOI, CitationType.BIORXIV)
    ]
    url_citations = [c for c in citations if c.type == CitationType.URL]
    pmid_citations = [c for c in citations if c.type == CitationType.PMID]

    assert len(doi_citations) >= 2  # Dataset A and C
    assert len(url_citations) >= 2  # Dataset A and B
    assert len(pmid_citations) >= 1  # Dataset B


@pytest.mark.ai_generated
def test_extract_citations_default_columns() -> None:
    """Test citation extraction with default column list."""
    path = FIXTURES_DIR / "with_citations.xlsx"
    data = read_spreadsheet(path)

    # Should use default columns: publication_url, doi, url, pmid, reference
    citations = extract_citations_from_spreadsheet(data)

    assert len(citations) > 0


@pytest.mark.ai_generated
def test_extract_citations_empty_cells() -> None:
    """Test that empty cells are skipped during citation extraction."""
    path = FIXTURES_DIR / "multicolumn_citations.xlsx"
    data = read_spreadsheet(path)

    # This spreadsheet has many empty cells
    citations = extract_citations_from_spreadsheet(data)

    # Should only get citations from non-empty cells
    assert all(c.value for c in citations)
    assert all(c.context for c in citations)


@pytest.mark.ai_generated
def test_extract_citations_nonexistent_columns() -> None:
    """Test citation extraction with non-existent columns."""
    path = FIXTURES_DIR / "simple.xlsx"
    data = read_spreadsheet(path)

    # Try to extract from columns that don't exist
    citations = extract_citations_from_spreadsheet(data, ["doi", "pmid"])

    # Should return empty list, not error
    assert citations == []


@pytest.mark.ai_generated
def test_convert_spreadsheet_to_tsv(tmp_path: Path) -> None:
    """Test full conversion pipeline to TSV."""
    input_path = FIXTURES_DIR / "with_citations.xlsx"
    output_path = tmp_path / "output.tsv"

    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
    )

    # Check output file exists
    assert output_path.exists()

    # Check citations were extracted
    assert len(result.citations) > 0

    # Verify TSV content
    content = output_path.read_text()
    assert "title\tpublication_url" in content
    assert "DANDI Archive" in content


@pytest.mark.ai_generated
def test_convert_spreadsheet_to_csv(tmp_path: Path) -> None:
    """Test full conversion pipeline to CSV."""
    input_path = FIXTURES_DIR / "simple.xlsx"
    output_path = tmp_path / "output.csv"

    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="csv",
        extract_citations_flag=False,
    )

    # Check output file exists
    assert output_path.exists()

    # Check no citations were extracted
    assert len(result.citations) == 0

    # Verify CSV content
    content = output_path.read_text()
    assert "name,value,notes" in content


@pytest.mark.ai_generated
def test_convert_spreadsheet_custom_citation_columns(tmp_path: Path) -> None:
    """Test conversion with custom citation columns."""
    input_path = FIXTURES_DIR / "multicolumn_citations.xlsx"
    output_path = tmp_path / "output.tsv"

    result = convert_spreadsheet(
        input_path=input_path,
        output_path=output_path,
        output_format="tsv",
        extract_citations_flag=True,
        citation_columns=["doi", "pmid"],  # Only scan these two
    )

    # Check citations were extracted from specified columns only
    assert len(result.citations) > 0

    # Should have DOI-like and/or PMID types
    citation_types = {c.type for c in result.citations}
    assert (
        CitationType.DOI in citation_types
        or CitationType.BIORXIV in citation_types
        or CitationType.PMID in citation_types
    )


@pytest.mark.ai_generated
def test_convert_spreadsheet_invalid_format(tmp_path: Path) -> None:
    """Test conversion with invalid output format."""
    input_path = FIXTURES_DIR / "simple.xlsx"
    output_path = tmp_path / "output.invalid"

    with pytest.raises(ValueError, match="Unsupported output format"):
        convert_spreadsheet(
            input_path=input_path,
            output_path=output_path,
            output_format="invalid",
        )


@pytest.mark.ai_generated
def test_read_nonexistent_file() -> None:
    """Test reading a file that doesn't exist."""
    path = FIXTURES_DIR / "nonexistent.xlsx"

    with pytest.raises(FileNotFoundError):
        read_spreadsheet(path)


@pytest.mark.ai_generated
def test_read_unsupported_format(tmp_path: Path) -> None:
    """Test reading a file with unsupported extension."""
    path = tmp_path / "test.txt"
    path.write_text("not a spreadsheet")

    with pytest.raises(ValueError, match="Unsupported file format"):
        read_spreadsheet(path)


@pytest.mark.ai_generated
def test_citation_context_includes_row_and_column() -> None:
    """Test that citation context includes row number and column name."""
    path = FIXTURES_DIR / "with_citations.xlsx"
    data = read_spreadsheet(path)

    citations = extract_citations_from_spreadsheet(data, ["publication_url"])

    # All citations should have context with row and column info
    for citation in citations:
        assert "Row" in citation.context
        assert "Column" in citation.context
        assert "publication_url" in citation.context


@pytest.mark.ai_generated
def test_spreadsheet_data_preserves_empty_strings() -> None:
    """Test that empty cells are converted to empty strings, not None."""
    path = FIXTURES_DIR / "multicolumn_citations.xlsx"
    data = read_spreadsheet(path)

    # Check that all values are strings (not None)
    for row in data.data:
        for value in row.values():
            assert isinstance(value, (str, int, float))
            # Empty cells should be empty strings
            if value == "":
                assert isinstance(value, str)
