#!/usr/bin/env python3
"""Create test spreadsheet fixtures for testing."""

from pathlib import Path

from openpyxl import Workbook


def create_simple_spreadsheet():
    """Create simple test spreadsheet without citations."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"

    # Headers
    ws.append(["name", "value", "notes"])

    # Data
    ws.append(["Item 1", "100", "First item"])
    ws.append(["Item 2", "200", "Second item"])
    ws.append(["Item 3", "300", "Third item"])

    output_path = Path(__file__).parent / "simple.xlsx"
    wb.save(output_path)
    print(f"Created: {output_path}")


def create_citations_spreadsheet():
    """Create spreadsheet with citations in columns."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Publications"

    # Headers
    ws.append(["title", "publication_url", "year", "notes"])

    # Data with various citation types
    ws.append([
        "DANDI Archive",
        "https://doi.org/10.1038/s41597-022-01896-6",
        "2022",
        "Primary paper",
    ])
    ws.append([
        "NWB Specification",
        "doi:10.1101/523035",
        "2019",
        "bioRxiv preprint",
    ])
    ws.append([
        "DataLad Paper",
        "arXiv:2012.03583",
        "2020",
        "arXiv",
    ])
    ws.append([
        "Example Study",
        "PMID:12345678",
        "2021",
        "PubMed",
    ])
    ws.append([
        "Website",
        "https://example.com/paper",
        "2023",
        "URL",
    ])

    output_path = Path(__file__).parent / "with_citations.xlsx"
    wb.save(output_path)
    print(f"Created: {output_path}")


def create_empty_spreadsheet():
    """Create empty spreadsheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Empty"

    output_path = Path(__file__).parent / "empty.xlsx"
    wb.save(output_path)
    print(f"Created: {output_path}")


def create_multicolumn_citations():
    """Create spreadsheet with citations in multiple columns."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"

    # Headers
    ws.append(["dataset", "doi", "url", "pmid"])

    # Data
    ws.append([
        "Dataset A",
        "10.1038/nature12345",
        "https://example.com/a",
        "",
    ])
    ws.append([
        "Dataset B",
        "",
        "https://example.com/b",
        "PMID:98765",
    ])
    ws.append([
        "Dataset C",
        "10.1101/2024.01.01.123456.v2",  # bioRxiv with version
        "",
        "",
    ])

    output_path = Path(__file__).parent / "multicolumn_citations.xlsx"
    wb.save(output_path)
    print(f"Created: {output_path}")


if __name__ == "__main__":
    create_simple_spreadsheet()
    create_citations_spreadsheet()
    create_empty_spreadsheet()
    create_multicolumn_citations()
    print("\n✓ All test fixtures created")
