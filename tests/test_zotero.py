"""Tests for Zotero integration."""

import json
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from docflow.config import DocflowConfig
from docflow.extract.citations import Citation, CitationType
from docflow.integrations.zotero import ZoteroClient


@pytest.fixture
def mock_config() -> DocflowConfig:
    """Create a mock configuration with Zotero settings."""
    config_data = {
        "project": {"name": "Test Project", "type": "generic"},
        "zotero": {
            "mode": "group",
            "group_id": "1234567",
            "collection_key": "ABCD1234",
            "api_key_env": "ZOTERO_API_KEY",
        },
    }
    return DocflowConfig(**config_data)


@pytest.fixture
def mock_zotero():
    """Create a mock pyzotero client."""
    with patch("docflow.integrations.zotero.zotero") as mock:
        zot_instance = MagicMock()
        mock.Zotero.return_value = zot_instance
        yield zot_instance


def test_zotero_client_init_group_mode(mock_zotero) -> None:
    """Test ZoteroClient initialization in group mode."""
    client = ZoteroClient(
        group_id="1234567",
        api_key="test_api_key",
        mode="group",
    )

    assert client.mode == "group"
    assert client.group_id == "1234567"
    assert client.api_key == "test_api_key"


def test_zotero_client_init_missing_api_key() -> None:
    """Test that ValueError raised when API key missing."""
    with pytest.raises(ValueError, match="API key is required"):
        ZoteroClient(group_id="123", api_key=None)


def test_zotero_client_init_missing_group_id() -> None:
    """Test that ValueError raised when group_id missing in group mode."""
    with pytest.raises(ValueError, match="group_id required"):
        ZoteroClient(group_id=None, api_key="test_key", mode="group")


def test_zotero_client_from_config(
    mock_config: DocflowConfig, mock_zotero, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test creating ZoteroClient from configuration."""
    monkeypatch.setenv("ZOTERO_API_KEY", "test_api_key")

    client = ZoteroClient.from_config(mock_config)

    assert client.group_id == "1234567"
    assert client.mode == "group"


def test_zotero_client_from_config_no_api_key(
    mock_config: DocflowConfig, mock_zotero
) -> None:
    """Test that ValueError raised when API key not in environment."""
    with pytest.raises(ValueError, match="API key not found"):
        ZoteroClient.from_config(mock_config)


def test_zotero_client_from_config_not_configured(mock_zotero) -> None:
    """Test that ValueError raised when Zotero not configured."""
    config_data = {
        "project": {"name": "Test Project", "type": "generic"},
    }
    config = DocflowConfig(**config_data)

    with pytest.raises(ValueError, match="Zotero not configured"):
        ZoteroClient.from_config(config)


def test_check_items_new(mock_zotero) -> None:
    """Test checking items not in Zotero."""
    # Mock existing items (empty)
    mock_zotero.items.return_value = []

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [
        Citation(type=CitationType.DOI, value="10.1038/nature12345"),
        Citation(type=CitationType.ARXIV, value="2301.12345"),
    ]

    result = client.check_items(citations)

    assert len(result["new"]) == 2
    assert len(result["existing"]) == 0
    assert len(result["failed"]) == 0


def test_check_items_existing(mock_zotero) -> None:
    """Test detecting existing items in Zotero."""
    # Mock existing items with DOI
    existing_item = {
        "data": {
            "DOI": "10.1038/nature12345",
            "title": "Existing Paper",
        }
    }
    mock_zotero.items.return_value = [existing_item]

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [
        Citation(type=CitationType.DOI, value="10.1038/nature12345"),
        Citation(type=CitationType.DOI, value="10.1016/j.cell.2023.01.012"),
    ]

    result = client.check_items(citations)

    assert len(result["existing"]) == 1
    assert len(result["new"]) == 1
    assert result["existing"][0].value == "10.1038/nature12345"


def test_check_items_biorxiv_normalization(mock_zotero) -> None:
    """Test that bioRxiv version normalization works in deduplication."""
    # Existing item has normalized DOI (without version)
    existing_item = {
        "data": {
            "DOI": "10.1101/2023.01.15.524123",
            "title": "bioRxiv Paper",
        }
    }
    mock_zotero.items.return_value = [existing_item]

    client = ZoteroClient(group_id="123", api_key="key")

    # Citation has version suffix
    citations = [
        Citation(type=CitationType.BIORXIV, value="10.1101/2023.01.15.524123.v2"),
    ]

    result = client.check_items(citations)

    # Should detect as existing due to normalization
    assert len(result["existing"]) == 1


def test_check_items_with_collection(mock_zotero) -> None:
    """Test checking items in a specific collection."""
    mock_zotero.collection_items.return_value = []

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [Citation(type=CitationType.DOI, value="10.1038/nature12345")]

    result = client.check_items(citations, collection_key="ABCD1234")

    # Should have called collection_items instead of items
    mock_zotero.collection_items.assert_called_once_with("ABCD1234")


def test_push_items_dry_run(mock_zotero) -> None:
    """Test that dry-run mode doesn't actually push."""
    mock_zotero.items.return_value = []

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [Citation(type=CitationType.DOI, value="10.1038/nature12345")]

    result = client.push_items(citations, dry_run=True)

    # Should not have called create_items
    mock_zotero.create_items.assert_not_called()

    # Should still return check result
    assert len(result["new"]) == 1


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_push_items_with_crossref(mock_urlopen, mock_zotero) -> None:
    """Test pushing items with CrossRef metadata fetch."""
    # Mock existing items (empty)
    mock_zotero.items.return_value = []

    # Mock CrossRef response
    crossref_metadata = {
        "type": "article-journal",
        "title": ["Test Paper"],
        "DOI": "10.1038/nature12345",
        "author": [{"given": "John", "family": "Doe"}],
        "container-title": ["Nature"],
        "issued": {"date-parts": [[2024, 1, 15]]},
    }

    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps(crossref_metadata).encode("utf-8")
    mock_response.__enter__.return_value = mock_response
    mock_response.__exit__.return_value = False
    mock_urlopen.return_value = mock_response

    # Mock item template
    mock_zotero.item_template.return_value = {
        "itemType": "journalArticle",
        "title": "",
        "creators": [],
    }

    # Mock successful create
    mock_zotero.create_items.return_value = {
        "successful": {"0": {"key": "ITEMKEY123"}},
        "failed": {},
    }

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [Citation(type=CitationType.DOI, value="10.1038/nature12345")]

    result = client.push_items(citations, dry_run=False)

    assert len(result["added"]) == 1
    assert len(result["failed"]) == 0

    # Should have called create_items
    mock_zotero.create_items.assert_called_once()


def test_push_items_skips_existing(mock_zotero) -> None:
    """Test that existing items are skipped."""
    # Mock existing items
    existing_item = {
        "data": {
            "DOI": "10.1038/nature12345",
        }
    }
    mock_zotero.items.return_value = [existing_item]

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [Citation(type=CitationType.DOI, value="10.1038/nature12345")]

    result = client.push_items(citations, dry_run=False)

    assert len(result["added"]) == 0
    assert len(result["skipped"]) == 1

    # Should not have called create_items
    mock_zotero.create_items.assert_not_called()


def test_export_bibtex(mock_zotero) -> None:
    """Test BibTeX export."""
    mock_items = [
        {"data": {"title": "Paper 1"}},
        {"data": {"title": "Paper 2"}},
    ]
    bibtex_content = """@article{doe2024,
  title = {Test Paper},
  author = {Doe, John},
  year = {2024}
}"""

    mock_zotero.collection_items.side_effect = [
        mock_items,  # First call returns items list
        bibtex_content,  # Second call with format="bibtex" returns BibTeX
    ]

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key="ABCD1234")

    assert "@article" in result
    assert "Doe, John" in result


def test_export_bibtex_to_file(mock_zotero, tmp_path: Path) -> None:
    """Test BibTeX export to file."""
    mock_zotero.collection_items.side_effect = [
        [{"data": {"title": "Paper"}}],
        "@article{test}",
    ]

    output_file = tmp_path / "references.bib"

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key="ABCD1234", output_path=output_file)

    assert output_file.exists()
    assert output_file.read_text() == "@article{test}"


def test_export_bibtex_empty_collection(mock_zotero) -> None:
    """Test BibTeX export with empty collection."""
    mock_zotero.collection_items.return_value = []

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key="ABCD1234")

    assert result == ""


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_fetch_crossref_metadata_success(mock_urlopen, mock_zotero) -> None:
    """Test successful CrossRef metadata fetch."""
    metadata = {
        "title": ["Test Paper"],
        "DOI": "10.1038/nature12345",
    }

    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps(metadata).encode("utf-8")
    mock_response.__enter__.return_value = mock_response
    mock_response.__exit__.return_value = False
    mock_urlopen.return_value = mock_response

    client = ZoteroClient(group_id="123", api_key="key")
    result = client._fetch_crossref_metadata("10.1038/nature12345")

    assert result is not None
    assert result["title"] == ["Test Paper"]


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_fetch_crossref_metadata_http_error(mock_urlopen, mock_zotero) -> None:
    """Test CrossRef metadata fetch with HTTP error."""
    import urllib.error

    mock_urlopen.side_effect = urllib.error.HTTPError(
        "url", 404, "Not Found", {}, None
    )

    client = ZoteroClient(group_id="123", api_key="key")
    result = client._fetch_crossref_metadata("10.1038/invalid")

    assert result is None


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_fetch_crossref_biorxiv_version_stripping(mock_urlopen, mock_zotero) -> None:
    """Test that bioRxiv version is stripped before fetching."""
    metadata = {"title": ["bioRxiv Paper"], "DOI": "10.1101/2023.01.15.524123"}

    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps(metadata).encode("utf-8")
    mock_response.__enter__.return_value = mock_response
    mock_response.__exit__.return_value = False
    mock_urlopen.return_value = mock_response

    client = ZoteroClient(group_id="123", api_key="key")

    # Fetch with version suffix
    result = client._fetch_crossref_metadata("10.1101/2023.01.15.524123.v2")

    # Should have called with normalized DOI (no version)
    call_args = mock_urlopen.call_args[0][0]
    assert "10.1101/2023.01.15.524123" in call_args.full_url
    assert ".v2" not in call_args.full_url

    # But result should preserve original DOI with version
    assert result["DOI"] == "10.1101/2023.01.15.524123.v2"


def test_crossref_to_zotero_item_basic(mock_zotero) -> None:
    """Test converting CrossRef metadata to Zotero item."""
    mock_zotero.item_template.return_value = {
        "itemType": "journalArticle",
        "title": "",
        "creators": [],
    }

    metadata = {
        "type": "article-journal",
        "title": ["Test Paper"],
        "DOI": "10.1038/nature12345",
        "author": [
            {"given": "John", "family": "Doe"},
            {"given": "Jane", "family": "Smith"},
        ],
        "container-title": ["Nature"],
        "volume": "123",
        "issue": "4",
        "page": "456-789",
        "issued": {"date-parts": [[2024, 1, 15]]},
    }

    client = ZoteroClient(group_id="123", api_key="key")
    item = client._crossref_to_zotero_item(metadata, "10.1038/nature12345")

    assert item["title"] == "Test Paper"
    assert item["DOI"] == "10.1038/nature12345"
    assert len(item["creators"]) == 2
    assert item["creators"][0]["lastName"] == "Doe"
    assert item["publicationTitle"] == "Nature"
    assert item["volume"] == "123"
    assert item["issue"] == "4"
    assert item["pages"] == "456-789"
    assert item["date"] == "2024-01-15"


def test_crossref_to_zotero_item_missing_title(mock_zotero) -> None:
    """Test handling metadata with missing title."""
    mock_zotero.item_template.return_value = {"itemType": "journalArticle"}

    metadata = {
        "type": "article-journal",
        "DOI": "10.1038/nature12345",
    }

    client = ZoteroClient(group_id="123", api_key="key")
    item = client._crossref_to_zotero_item(metadata, "10.1038/nature12345")

    # Should use DOI as fallback title
    assert "10.1038/nature12345" in item["title"]


def test_normalize_doi_regular() -> None:
    """Test DOI normalization for regular DOIs."""
    normalized = ZoteroClient._normalize_doi("10.1038/nature12345")
    assert normalized == "10.1038/nature12345"


def test_normalize_doi_biorxiv() -> None:
    """Test DOI normalization strips bioRxiv version."""
    normalized = ZoteroClient._normalize_doi("10.1101/2023.01.15.524123.v2")
    assert normalized == "10.1101/2023.01.15.524123"


@pytest.mark.ai_generated
def test_create_item_from_citation_arxiv(mock_zotero) -> None:
    """Test creating Zotero item from arXiv citation."""
    mock_zotero.item_template.return_value = {"itemType": "preprint"}

    client = ZoteroClient(group_id="123", api_key="key")
    citation = Citation(type=CitationType.ARXIV, value="2301.12345")

    item = client._create_item_from_citation(citation)

    assert item is not None
    assert "2301.12345" in item["title"]
    assert "arxiv.org" in item["url"]


@pytest.mark.ai_generated
def test_create_item_from_citation_pmid(mock_zotero) -> None:
    """Test creating Zotero item from PMID citation."""
    mock_zotero.item_template.return_value = {"itemType": "journalArticle"}

    client = ZoteroClient(group_id="123", api_key="key")
    citation = Citation(type=CitationType.PMID, value="12345678")

    item = client._create_item_from_citation(citation)

    assert item is not None
    assert "PMID" in item["extra"]


@pytest.mark.ai_generated
def test_create_item_from_citation_url(mock_zotero) -> None:
    """Test creating Zotero item from URL citation."""
    mock_zotero.item_template.return_value = {"itemType": "webpage"}

    client = ZoteroClient(group_id="123", api_key="key")
    citation = Citation(type=CitationType.URL, value="https://example.com/paper")

    item = client._create_item_from_citation(citation)

    assert item is not None
    assert item["url"] == "https://example.com/paper"
