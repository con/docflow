"""Spreadsheet conversion with citation extraction."""

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from docflow.extract.citations import Citation, extract_citations


@dataclass
class SpreadsheetData:
    """Spreadsheet data with metadata and citations."""

    data: list[dict[str, Any]]  # Row data as list of dicts
    headers: list[str]  # Column headers
    source_file: str  # Original filename
    citations: list[Citation] = field(default_factory=list)

    def to_tsv(self, output_path: Path) -> None:
        """Write data to TSV format.

        Args:
            output_path: Path to output TSV file
        """
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=self.headers, delimiter="\t", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(self.data)

    def to_csv(self, output_path: Path) -> None:
        """Write data to CSV format.

        Args:
            output_path: Path to output CSV file
        """
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.headers, lineterminator="\n")
            writer.writeheader()
            writer.writerows(self.data)

    def to_dict(self) -> dict[str, Any]:
        """Convert to JSON-serializable dictionary.

        Returns:
            Dictionary with data, headers, and citations
        """
        return {
            "data": self.data,
            "headers": self.headers,
            "source_file": self.source_file,
            "citations": [c.to_dict() for c in self.citations],
        }


def read_spreadsheet(path: Path, sheet_name: str | None = None) -> SpreadsheetData:
    """Read Excel/Google Sheets file.

    Supports: .xlsx, .xls, .ods

    Args:
        path: Path to spreadsheet file
        sheet_name: Sheet name to read (default: active sheet)

    Returns:
        SpreadsheetData with rows as list of dicts

    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If file format not supported
    """
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    # Check extension
    ext = path.suffix.lower()
    if ext not in [".xlsx", ".xls", ".xlsm"]:
        raise ValueError(
            f"Unsupported file format: {ext}. Supported: .xlsx, .xls, .xlsm"
        )

    # Load workbook
    try:
        wb = load_workbook(filename=path, read_only=True, data_only=True)
    except Exception as e:
        raise ValueError(f"Failed to read spreadsheet: {e}")

    # Get worksheet
    if sheet_name:
        if sheet_name not in wb.sheetnames:
            raise ValueError(
                f"Sheet '{sheet_name}' not found. Available: {wb.sheetnames}"
            )
        ws = wb[sheet_name]
    else:
        ws = wb.active

    # Read data
    rows = list(ws.iter_rows(values_only=True))

    if not rows:
        return SpreadsheetData(data=[], headers=[], source_file=path.name)

    # First row is headers
    headers = [str(h) if h is not None else f"Column{i}" for i, h in enumerate(rows[0])]

    # Convert rows to list of dicts
    data = []
    for row in rows[1:]:  # Skip header row
        # Skip empty rows
        if all(cell is None or str(cell).strip() == "" for cell in row):
            continue

        row_dict = {}
        for i, header in enumerate(headers):
            value = row[i] if i < len(row) else None
            # Convert None to empty string for consistency
            row_dict[header] = value if value is not None else ""

        data.append(row_dict)

    wb.close()

    return SpreadsheetData(data=data, headers=headers, source_file=path.name)


def extract_citations_from_spreadsheet(
    spreadsheet: SpreadsheetData, citation_columns: list[str] | None = None
) -> list[Citation]:
    """Extract citations from specified columns.

    Args:
        spreadsheet: SpreadsheetData object
        citation_columns: Column names to scan for citations
                         (default: ["publication_url", "doi", "url", "pmid"])

    Returns:
        List of Citation objects found in the columns
    """
    if citation_columns is None:
        citation_columns = ["publication_url", "doi", "url", "pmid", "reference"]

    all_citations: list[Citation] = []

    # Find which columns exist
    existing_columns = [col for col in citation_columns if col in spreadsheet.headers]

    if not existing_columns:
        return all_citations

    # Scan each row for citations
    for row_idx, row in enumerate(spreadsheet.data):
        for col_name in existing_columns:
            cell_value = row.get(col_name, "")

            # Skip empty cells
            if not cell_value or str(cell_value).strip() == "":
                continue

            # Extract citations from cell value
            citations = extract_citations(str(cell_value), extract_context=False)

            # Add row context to citations
            for citation in citations:
                # Store row number in context for reference
                citation.context = f"Row {row_idx + 2}, Column '{col_name}'"
                all_citations.append(citation)

    return all_citations


def convert_spreadsheet(
    input_path: Path,
    output_path: Path,
    output_format: str = "tsv",
    extract_citations_flag: bool = True,
    citation_columns: list[str] | None = None,
) -> SpreadsheetData:
    """Convert spreadsheet with optional citation extraction.

    Args:
        input_path: Path to input spreadsheet
        output_path: Path to output file
        output_format: Output format ("tsv" or "csv")
        extract_citations_flag: Whether to extract citations
        citation_columns: Columns to scan for citations

    Returns:
        SpreadsheetData object with data and citations

    Raises:
        ValueError: If output format not supported
    """
    # Read spreadsheet
    spreadsheet = read_spreadsheet(input_path)

    # Extract citations if requested
    if extract_citations_flag:
        spreadsheet.citations = extract_citations_from_spreadsheet(
            spreadsheet, citation_columns
        )

    # Write output
    if output_format == "tsv":
        spreadsheet.to_tsv(output_path)
    elif output_format == "csv":
        spreadsheet.to_csv(output_path)
    else:
        raise ValueError(f"Unsupported output format: {output_format}")

    return spreadsheet
