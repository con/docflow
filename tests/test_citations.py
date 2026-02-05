"""Tests for citation detection and parsing."""

import pytest

from docflow.extract.citations import (
    Citation,
    CitationType,
    extract_citations,
    format_citation_summary,
    identify_citation_metadata,
)


def test_extract_doi_simple() -> None:
    """Test DOI pattern matching."""
    text = "See 10.1038/nature12345 for details"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.DOI
    assert citations[0].value == "10.1038/nature12345"


def test_extract_doi_with_complex_suffix() -> None:
    """Test DOI with complex suffix characters."""
    text = "DOI: 10.1016/j.cell.2023.01.012(23)00456-7"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.DOI
    assert "10.1016/j.cell.2023.01.012" in citations[0].value


def test_extract_doi_trailing_punctuation() -> None:
    """Test DOI with trailing punctuation stripped."""
    text = "Found in 10.1038/nature12345."
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].value == "10.1038/nature12345"


def test_extract_biorxiv_doi() -> None:
    """Test bioRxiv DOI detection."""
    text = "Preprint: 10.1101/2023.01.15.524123"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.BIORXIV
    assert citations[0].value == "10.1101/2023.01.15.524123"


def test_extract_biorxiv_version_normalization() -> None:
    """Test that bioRxiv .v1, .v2 suffixes are normalized."""
    text = "See bioRxiv: 10.1101/2023.01.15.524123.v2"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.BIORXIV
    assert citations[0].value == "10.1101/2023.01.15.524123.v2"
    assert citations[0].normalize() == "10.1101/2023.01.15.524123"


def test_extract_arxiv_simple() -> None:
    """Test arXiv pattern matching."""
    text = "See arXiv:2301.12345 for more"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.ARXIV
    assert citations[0].value == "2301.12345"


def test_extract_arxiv_case_insensitive() -> None:
    """Test arXiv detection is case-insensitive."""
    text = "ARXIV:2301.12345"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.ARXIV


def test_extract_pmid_simple() -> None:
    """Test PMID pattern matching."""
    text = "PMID: 12345678"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.PMID
    assert citations[0].value == "12345678"


def test_extract_pmid_no_space() -> None:
    """Test PMID without space after colon."""
    text = "PMID:12345678"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].value == "12345678"


def test_extract_pmid_case_insensitive() -> None:
    """Test PMID detection is case-insensitive."""
    text = "pmid: 12345678"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.PMID


def test_extract_url_http() -> None:
    """Test HTTP URL detection."""
    text = "Visit http://example.com/paper for more"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.URL
    assert citations[0].value == "http://example.com/paper"


def test_extract_url_https() -> None:
    """Test HTTPS URL detection."""
    text = "Visit https://example.com/paper for more"
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].type == CitationType.URL
    assert citations[0].value == "https://example.com/paper"


def test_extract_url_trailing_punctuation() -> None:
    """Test URL with trailing punctuation stripped."""
    text = "See https://example.com/paper."
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 1
    assert citations[0].value == "https://example.com/paper"


def test_extract_url_skips_doi_urls() -> None:
    """Test that URLs containing already-detected DOIs are skipped."""
    text = "DOI available at https://doi.org/10.1038/nature12345"
    citations = extract_citations(text, extract_context=False)

    # Should detect DOI but not the doi.org URL
    doi_citations = [c for c in citations if c.type == CitationType.DOI]
    url_citations = [c for c in citations if c.type == CitationType.URL]

    assert len(doi_citations) == 1
    # The URL is skipped because it contains the DOI we already detected
    assert len(url_citations) == 0


def test_extract_multiple_citations() -> None:
    """Test text with multiple citation types."""
    text = """
    See 10.1038/nature12345 and arXiv:2301.12345.
    Also PMID: 98765432 and https://example.com/paper
    """
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 4

    types = {c.type for c in citations}
    assert CitationType.DOI in types
    assert CitationType.ARXIV in types
    assert CitationType.PMID in types
    assert CitationType.URL in types


def test_extract_no_citations() -> None:
    """Test text without citations."""
    text = "This is just regular text without any citations."
    citations = extract_citations(text, extract_context=False)

    assert len(citations) == 0


def test_extract_citations_with_context() -> None:
    """Test citation extraction with context."""
    text = "This paper discusses 10.1038/nature12345 in detail."
    citations = extract_citations(text, extract_context=True)

    assert len(citations) == 1
    assert citations[0].context != ""
    assert "10.1038/nature12345" in citations[0].context
    assert "discusses" in citations[0].context or "detail" in citations[0].context


def test_citation_normalize_regular_doi() -> None:
    """Test that regular DOI normalization returns same value."""
    citation = Citation(
        type=CitationType.DOI,
        value="10.1038/nature12345",
    )

    assert citation.normalize() == "10.1038/nature12345"


def test_citation_normalize_biorxiv_with_version() -> None:
    """Test bioRxiv normalization strips version."""
    citation = Citation(
        type=CitationType.BIORXIV,
        value="10.1101/2023.01.15.524123.v3",
    )

    assert citation.normalize() == "10.1101/2023.01.15.524123"


def test_citation_normalize_arxiv() -> None:
    """Test that arXiv normalization returns same value."""
    citation = Citation(
        type=CitationType.ARXIV,
        value="2301.12345",
    )

    assert citation.normalize() == "2301.12345"


def test_citation_to_dict() -> None:
    """Test converting Citation to dictionary."""
    citation = Citation(
        type=CitationType.DOI,
        value="10.1038/nature12345",
        context="...discusses [10.1038/nature12345] in detail...",
    )

    d = citation.to_dict()

    assert d["type"] == "doi"
    assert d["value"] == "10.1038/nature12345"
    assert d["normalized"] == "10.1038/nature12345"
    assert "context" in d


def test_identify_citation_metadata_year() -> None:
    """Test identifying year from text."""
    text = "Smith et al., 2023 showed that..."
    metadata = identify_citation_metadata(text)

    assert metadata["year"] == "2023"


def test_identify_citation_metadata_author() -> None:
    """Test identifying author pattern."""
    text = "Smith et al. demonstrated"
    metadata = identify_citation_metadata(text)

    assert "Smith" in metadata["authors"]


def test_identify_citation_metadata_author_and_year() -> None:
    """Test identifying both author and year."""
    text = "Jones et al., 2022 reported"
    metadata = identify_citation_metadata(text)

    assert metadata["year"] == "2022"
    assert "Jones" in metadata["authors"]


def test_identify_citation_metadata_none() -> None:
    """Test text without citation metadata."""
    text = "This is just regular text"
    metadata = identify_citation_metadata(text)

    assert metadata["year"] is None
    assert len(metadata["authors"]) == 0


def test_format_citation_summary_empty() -> None:
    """Test formatting empty citations list."""
    summary = format_citation_summary([])

    assert "No citations found" in summary


def test_format_citation_summary_single() -> None:
    """Test formatting single citation."""
    citations = [
        Citation(type=CitationType.DOI, value="10.1038/nature12345")
    ]
    summary = format_citation_summary(citations)

    assert "1 citation" in summary
    assert "DOI" in summary
    assert "10.1038/nature12345" in summary


def test_format_citation_summary_multiple() -> None:
    """Test formatting multiple citations."""
    citations = [
        Citation(type=CitationType.DOI, value="10.1038/nature12345"),
        Citation(type=CitationType.ARXIV, value="2301.12345"),
    ]
    summary = format_citation_summary(citations)

    assert "2 citation" in summary
    assert "DOI" in summary
    assert "ARXIV" in summary


def test_format_citation_summary_with_normalization() -> None:
    """Test formatting shows normalization."""
    citations = [
        Citation(type=CitationType.BIORXIV, value="10.1101/2023.01.15.524123.v2")
    ]
    summary = format_citation_summary(citations)

    assert "10.1101/2023.01.15.524123.v2" in summary
    assert "10.1101/2023.01.15.524123" in summary  # Normalized version
    assert "→" in summary  # Arrow indicating normalization


def test_real_world_comment_example() -> None:
    """Test with a real-world comment example."""
    text = """
    Add citation: Smith et al., 2023 showed improved performance.
    DOI: 10.1038/nn.4500
    Also see arXiv:2301.12345 for related work.
    """
    citations = extract_citations(text, extract_context=False)

    # Should find both DOI and arXiv
    assert len(citations) >= 2

    doi_found = any(c.type == CitationType.DOI and "10.1038/nn.4500" in c.value for c in citations)
    arxiv_found = any(c.type == CitationType.ARXIV and c.value == "2301.12345" for c in citations)

    assert doi_found
    assert arxiv_found
