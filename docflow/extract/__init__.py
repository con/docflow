"""Document metadata extraction modules."""

from docflow.extract.citations import (
    Citation,
    CitationType,
    extract_citations,
    format_citation_summary,
    identify_citation_metadata,
)
from docflow.extract.docx import (
    Comment,
    extract_comments_from_docx,
    format_comments_as_json,
    format_relative_time,
    group_comments_by_thread,
)

__all__ = [
    "Citation",
    "CitationType",
    "Comment",
    "extract_citations",
    "extract_comments_from_docx",
    "format_citation_summary",
    "format_comments_as_json",
    "format_relative_time",
    "group_comments_by_thread",
    "identify_citation_metadata",
]
