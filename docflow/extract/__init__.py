"""Document metadata extraction modules."""

from docflow.extract.citations import (
    Citation,
    CitationType,
    extract_citations,
    format_citation_summary,
    identify_citation_metadata,
)

__all__ = [
    "Citation",
    "CitationType",
    "extract_citations",
    "format_citation_summary",
    "identify_citation_metadata",
]
