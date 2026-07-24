"""Citation detection and parsing from text."""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CitationType(Enum):
    """Types of citations that can be detected."""

    DOI = "doi"
    ARXIV = "arxiv"
    PMID = "pmid"
    BIORXIV = "biorxiv"
    MEDRXIV = "medrxiv"
    URL = "url"
    UNKNOWN = "unknown"


@dataclass
class Citation:
    """Detected citation with type and value."""

    type: CitationType
    value: str
    context: str = field(default="")  # Surrounding text
    raw_text: str = field(default="")  # Original text containing citation
    collection: str | None = field(default=None)  # Optional Zotero collection key
    tags: list[str] = field(default_factory=list)  # Optional tags for routing

    def normalize(self) -> str:
        """Normalize citation value (e.g., strip bioRxiv version).

        Returns:
            Normalized citation value
        """
        if self.type in (CitationType.BIORXIV, CitationType.MEDRXIV, CitationType.DOI):
            # Remove version suffix like .v1, .v2, etc. from bioRxiv/medRxiv DOIs
            if self.value.startswith("10.1101/"):  # bioRxiv/medRxiv prefix
                normalized = re.sub(r"\.v\d+$", "", self.value)
                return normalized
        return self.value

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Returns:
            Dictionary representation
        """
        d: dict[str, Any] = {
            "type": self.type.value,
            "value": self.value,
            "normalized": self.normalize(),
            "context": self.context,
        }
        if self.collection is not None:
            d["collection"] = self.collection
        if self.tags:
            d["tags"] = list(self.tags)
        return d


# Regex patterns for citation detection
# DOIs can contain alphanumerics, /, ., -, _, ()
# Stop at whitespace, colons (often used as "DOI: "), or common delimiters
DOI_PATTERN = re.compile(r"10\.\d{4,}/[^\s:,;]+")

# arXiv IDs: arXiv:YYMM.NNNNN or arXiv:YYMM.NNNN
ARXIV_PATTERN = re.compile(r"arXiv:(\d{4}\.\d{4,5})", re.IGNORECASE)

# PubMed IDs: PMID followed by digits
PMID_PATTERN = re.compile(r"PMID:?\s*(\d+)", re.IGNORECASE)

# URLs: http:// or https://
URL_PATTERN = re.compile(r"https?://[^\s]+")

# Year: 4 digits in range 1900-2099
YEAR_PATTERN = re.compile(r"\b(19\d{2}|20\d{2})\b")

# Author patterns: "Name et al." or "Name & Name"
AUTHOR_PATTERN = re.compile(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+et al\.?")


def extract_citations(text: str, extract_context: bool = True) -> list[Citation]:
    """Extract citations from text using pattern matching.

    Detects: DOI, arXiv, PMID, bioRxiv, URLs

    Args:
        text: Text to search for citations
        extract_context: Include surrounding text as context

    Returns:
        List of Citation objects with type and value
    """
    citations: list[Citation] = []

    # Extract DOIs
    for match in DOI_PATTERN.finditer(text):
        doi = match.group(0).rstrip(".,;):")
        # Remove "DOI" suffix that sometimes appears when URLs are concatenated
        if doi.upper().endswith("DOI"):
            doi = doi[:-3]

        # Determine if this is bioRxiv/medRxiv
        citation_type = CitationType.DOI
        if doi.startswith("10.1101/"):
            # bioRxiv/medRxiv use 10.1101/ prefix
            citation_type = CitationType.BIORXIV

        context_text = _extract_context(text, match.start(), match.end()) if extract_context else ""

        citations.append(
            Citation(
                type=citation_type,
                value=doi,
                context=context_text,
                raw_text=text,
            )
        )

    # Extract arXiv IDs
    for match in ARXIV_PATTERN.finditer(text):
        arxiv_id = match.group(1)  # Capture group without "arXiv:" prefix
        context_text = _extract_context(text, match.start(), match.end()) if extract_context else ""

        citations.append(
            Citation(
                type=CitationType.ARXIV,
                value=arxiv_id,
                context=context_text,
                raw_text=text,
            )
        )

    # Extract PMIDs
    for match in PMID_PATTERN.finditer(text):
        pmid = match.group(1)  # Capture group with just the digits
        context_text = _extract_context(text, match.start(), match.end()) if extract_context else ""

        citations.append(
            Citation(
                type=CitationType.PMID,
                value=pmid,
                context=context_text,
                raw_text=text,
            )
        )

    # Extract URLs (if not already captured as DOI)
    for match in URL_PATTERN.finditer(text):
        url = match.group(0).rstrip(".,;)")

        # Skip if this URL is a DOI that we already captured
        if any(c.value in url for c in citations if c.type == CitationType.DOI):
            continue

        context_text = _extract_context(text, match.start(), match.end()) if extract_context else ""

        citations.append(
            Citation(
                type=CitationType.URL,
                value=url,
                context=context_text,
                raw_text=text,
            )
        )

    return citations


def _extract_context(text: str, start: int, end: int, context_chars: int = 50) -> str:
    """Extract surrounding context for a match.

    Args:
        text: Full text
        start: Start position of match
        end: End position of match
        context_chars: Number of characters to include before/after

    Returns:
        Context string with match highlighted
    """
    # Get context before and after
    context_start = max(0, start - context_chars)
    context_end = min(len(text), end + context_chars)

    before = text[context_start:start]
    matched = text[start:end]
    after = text[end:context_end]

    # Clean up whitespace
    before = before.lstrip()
    after = after.rstrip()

    # Add ellipsis if we truncated
    prefix = "..." if context_start > 0 else ""
    suffix = "..." if context_end < len(text) else ""

    return f"{prefix}{before}[{matched}]{after}{suffix}"


def identify_citation_metadata(text: str) -> dict[str, Any]:
    """Identify additional citation metadata from text.

    Looks for:
    - Author patterns (Name et al.)
    - Year (4-digit number)
    - Title hints

    Args:
        text: Comment or citation text

    Returns:
        Dictionary with identified metadata
    """
    metadata: dict[str, Any] = {
        "authors": [],
        "year": None,
    }

    # Look for year
    year_match = YEAR_PATTERN.search(text)
    if year_match:
        metadata["year"] = year_match.group(1)

    # Look for author patterns
    author_match = AUTHOR_PATTERN.search(text)
    if author_match:
        metadata["authors"].append(author_match.group(1))

    return metadata


def format_citation_summary(citations: list[Citation]) -> str:
    """Format citations as a human-readable summary.

    Args:
        citations: List of Citation objects

    Returns:
        Formatted summary string
    """
    if not citations:
        return "No citations found."

    lines = [f"Found {len(citations)} citation(s):"]
    for i, citation in enumerate(citations, 1):
        normalized = citation.normalize()
        if normalized != citation.value:
            lines.append(
                f"  {i}. {citation.type.value.upper()}: {citation.value} → {normalized}"
            )
        else:
            lines.append(f"  {i}. {citation.type.value.upper()}: {citation.value}")

    return "\n".join(lines)
