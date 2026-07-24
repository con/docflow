"""Tests for Zotero integration."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml as _yaml

from docflow.config import DocflowConfig
from docflow.extract.citations import Citation, CitationType
from docflow.integrations.zotero import (
    CollectionNode,
    LibraryResolutionError,
    RouteMatchError,
    RoutingRule,
    RoutingRules,
    ZoteroClient,
    resolve_library_from_key,
    slugify_name,
)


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

    _ = client.check_items(citations, collection_key="ABCD1234")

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


def _mock_export_response(body: str, total: int) -> MagicMock:
    """Build a urllib.urlopen context manager that returns ``body`` bytes
    and reports ``Total-Results`` in its headers."""
    resp = MagicMock()
    resp.read.return_value = body.encode("utf-8")
    resp.headers = {"Total-Results": str(total)}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex(mock_urlopen, mock_zotero) -> None:
    """Group-collection BibTeX export uses the correct endpoint."""
    bibtex_content = "@article{doe2024,\n  title = {Test Paper},\n  author = {Doe, John},\n  year = {2024}\n}"
    mock_urlopen.return_value = _mock_export_response(bibtex_content, total=1)

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key="ABCD1234")

    assert "@article" in result
    assert "Doe, John" in result
    # Assert URL structure: /groups/123/collections/ABCD1234/items?format=bibtex...
    call_url = mock_urlopen.call_args[0][0].full_url
    assert "/groups/123/collections/ABCD1234/items" in call_url
    assert "format=bibtex" in call_url


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_to_file(mock_urlopen, mock_zotero, tmp_path: Path) -> None:
    """BibTeX export writes to file when output_path is given."""
    mock_urlopen.return_value = _mock_export_response("@article{test}", total=1)
    output_file = tmp_path / "references.bib"

    client = ZoteroClient(group_id="123", api_key="key")
    _ = client.export_bibtex(collection_key="ABCD1234", output_path=output_file)

    assert output_file.exists()
    assert "@article{test}" in output_file.read_text()


@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_empty_collection(mock_urlopen, mock_zotero) -> None:
    """Empty collection returns an empty string."""
    mock_urlopen.return_value = _mock_export_response("", total=0)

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


# ---------------------------------------------------------------------------
# Group-wide export, pagination, format variants
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_group_wide(mock_urlopen, mock_zotero) -> None:
    """collection_key=None hits the group-items endpoint, not a collection."""
    mock_urlopen.return_value = _mock_export_response("@article{one}", total=1)

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key=None)

    assert "@article" in result
    url = mock_urlopen.call_args[0][0].full_url
    assert "/groups/123/items" in url
    assert "/collections/" not in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_user_mode(mock_urlopen, mock_zotero) -> None:
    """Personal library uses /users/<id>/items."""
    mock_urlopen.return_value = _mock_export_response("@article{p}", total=1)

    client = ZoteroClient(group_id="99", api_key="k", mode="personal")
    _ = client.export_bibtex(collection_key=None)

    url = mock_urlopen.call_args[0][0].full_url
    assert "/users/99/items" in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_paginates(mock_urlopen, mock_zotero) -> None:
    """Reads all pages when Total-Results > page size."""
    page1 = "\n\n".join(f"@article{{p{i}}}" for i in range(100))
    page2 = "\n\n".join(f"@article{{p{i}}}" for i in range(100, 150))
    # Both responses report the same Total-Results
    mock_urlopen.side_effect = [
        _mock_export_response(page1, total=150),
        _mock_export_response(page2, total=150),
    ]

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key=None)

    # Both pages captured
    assert "@article{p0}" in result
    assert "@article{p99}" in result
    assert "@article{p100}" in result
    assert "@article{p149}" in result
    # Two requests were made, with different `start=` offsets
    urls = [call.args[0].full_url for call in mock_urlopen.call_args_list]
    assert len(urls) == 2
    assert "start=0" in urls[0]
    assert "start=100" in urls[1]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_stops_when_total_reached(mock_urlopen, mock_zotero) -> None:
    """No extra request when the first page contains everything."""
    mock_urlopen.return_value = _mock_export_response("@article{a}\n@article{b}", total=2)

    client = ZoteroClient(group_id="123", api_key="key")
    _ = client.export_bibtex(collection_key=None)

    assert mock_urlopen.call_count == 1


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_csljson_returns_merged_json_array(mock_urlopen, mock_zotero) -> None:
    """CSL-JSON is merged into a single JSON array across paginated requests."""
    # total > page size so we actually paginate
    page1 = json.dumps([{"id": f"a{i}"} for i in range(100)])
    page2 = json.dumps([{"id": "b0"}, {"id": "b1"}])
    mock_urlopen.side_effect = [
        _mock_export_response(page1, total=102),
        _mock_export_response(page2, total=102),
    ]

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key=None, format="csljson")

    parsed = json.loads(result)
    assert len(parsed) == 102
    assert parsed[0] == {"id": "a0"}
    assert parsed[-1] == {"id": "b1"}
    # Format param was forwarded on the URL
    url = mock_urlopen.call_args_list[0].args[0].full_url
    assert "format=csljson" in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_ris_passes_format_through(mock_urlopen, mock_zotero) -> None:
    """RIS format is passed through in the URL."""
    ris = "TY  - JOUR\nTI  - Test\nER  - "
    mock_urlopen.return_value = _mock_export_response(ris, total=1)

    client = ZoteroClient(group_id="123", api_key="key")
    result = client.export_bibtex(collection_key=None, format="ris")

    assert "TY  - JOUR" in result
    url = mock_urlopen.call_args_list[0].args[0].full_url
    assert "format=ris" in url


@pytest.mark.ai_generated
def test_export_bibtex_rejects_unknown_format(mock_zotero) -> None:
    """Bad format raises ValueError before any HTTP call."""
    client = ZoteroClient(group_id="123", api_key="key")
    with pytest.raises(ValueError, match="Unsupported export format"):
        client.export_bibtex(format="endnote")


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_bibtex_http_error_wrapped(mock_urlopen, mock_zotero) -> None:
    """HTTP errors surface as ValueError."""
    import urllib.error

    mock_urlopen.side_effect = urllib.error.HTTPError(
        "https://api.zotero.org/x", 500, "boom", {}, None
    )

    client = ZoteroClient(group_id="123", api_key="key")
    with pytest.raises(ValueError, match="Failed to export from Zotero"):
        client.export_bibtex(collection_key=None)


# ---------------------------------------------------------------------------
# Per-collection routing
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
def test_resolve_collection_per_citation_wins(mock_zotero) -> None:
    """Explicit citation.collection beats every other source."""
    c = Citation(
        type=CitationType.DOI,
        value="10.1/x",
        collection="PER-ITEM",
        tags=["biosketch"],
    )
    rules = RoutingRules(
        default_collection="DEFAULT",
        routes=[RoutingRule({"tag": "biosketch"}, "TAGGED")],
    )
    assert ZoteroClient._resolve_collection(c, "CLI", rules) == "PER-ITEM"


@pytest.mark.ai_generated
def test_resolve_collection_rule_beats_default(mock_zotero) -> None:
    c = Citation(type=CitationType.DOI, value="10.1/x", tags=["biosketch"])
    rules = RoutingRules(
        default_collection="DEFAULT",
        routes=[RoutingRule({"tag": "biosketch"}, "TAGGED")],
    )
    assert ZoteroClient._resolve_collection(c, "CLI", rules) == "TAGGED"


@pytest.mark.ai_generated
def test_resolve_collection_rules_default_beats_cli(mock_zotero) -> None:
    c = Citation(type=CitationType.DOI, value="10.1/nomatch")
    rules = RoutingRules(default_collection="RULES-DEFAULT", routes=[])
    assert ZoteroClient._resolve_collection(c, "CLI", rules) == "RULES-DEFAULT"


@pytest.mark.ai_generated
def test_resolve_collection_cli_flag_fallback(mock_zotero) -> None:
    c = Citation(type=CitationType.DOI, value="10.1/x")
    assert ZoteroClient._resolve_collection(c, "CLI", None) == "CLI"


@pytest.mark.ai_generated
def test_resolve_collection_none_when_no_source(mock_zotero) -> None:
    c = Citation(type=CitationType.DOI, value="10.1/x")
    assert ZoteroClient._resolve_collection(c, None, None) is None


@pytest.mark.ai_generated
def test_routing_rule_doi_prefix(mock_zotero) -> None:
    rule = RoutingRule({"doi_prefix": "10.1016/j.cell"}, "CELL")
    assert rule.matches(Citation(type=CitationType.DOI, value="10.1016/j.cell.2023.1"))
    assert not rule.matches(Citation(type=CitationType.DOI, value="10.1038/nature"))
    # Non-DOI citation never matches doi_prefix
    assert not rule.matches(Citation(type=CitationType.URL, value="10.1016/j.cell.x"))


@pytest.mark.ai_generated
def test_routing_rule_tag(mock_zotero) -> None:
    rule = RoutingRule({"tag": "biosketch"}, "BIO")
    assert rule.matches(
        Citation(type=CitationType.DOI, value="10.1/x", tags=["biosketch"])
    )
    assert not rule.matches(Citation(type=CitationType.DOI, value="10.1/x"))


@pytest.mark.ai_generated
def test_routing_rule_empty_match_never_matches(mock_zotero) -> None:
    rule = RoutingRule({}, "X")
    assert not rule.matches(Citation(type=CitationType.DOI, value="10.1/x"))


@pytest.mark.ai_generated
def test_routing_rules_from_file(tmp_path: Path, mock_zotero) -> None:
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(
        "default_collection: DEFAULT\n"
        "routes:\n"
        "  - match: {tag: biosketch}\n"
        "    collection: BIO\n"
        "  - match: {doi_prefix: '10.1016/j.cell'}\n"
        "    collection: CELL\n"
    )
    rules = RoutingRules.from_file(rules_path)
    assert rules.default_collection == "DEFAULT"
    assert len(rules.routes) == 2
    assert rules.routes[0].collection == "BIO"
    assert rules.routes[1].match["doi_prefix"] == "10.1016/j.cell"


@pytest.mark.ai_generated
def test_routing_rules_from_file_invalid(tmp_path: Path, mock_zotero) -> None:
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text("routes:\n  - collection: NOMATCH\n")  # missing match
    with pytest.raises(RouteMatchError):
        RoutingRules.from_file(rules_path)


@pytest.mark.ai_generated
def test_push_items_routes_by_per_citation_collection(mock_zotero) -> None:
    """A citation carrying its own collection routes there, not to --collection."""
    mock_zotero.items.return_value = []
    mock_zotero.collection_items.return_value = []
    mock_zotero.item_template.return_value = {"itemType": "webpage"}
    mock_zotero.create_items.return_value = {"successful": {"0": {"key": "K"}}, "failed": {}}

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [
        Citation(type=CitationType.URL, value="https://a.example", collection="PER-ITEM"),
    ]

    result = client.push_items(citations, collection_key="DEFAULT")

    assert len(result["added"]) == 1
    # Collection assigned at create time, not via addto_collection
    mock_zotero.addto_collection.assert_not_called()
    created = mock_zotero.create_items.call_args.args[0][0]
    assert created["collections"] == ["PER-ITEM"]


@pytest.mark.ai_generated
def test_push_items_routes_by_rules(mock_zotero) -> None:
    """Rules assign different collections to different citations."""
    mock_zotero.items.return_value = []
    mock_zotero.collection_items.return_value = []
    # Fresh dict per call — real pyzotero deep-copies templates.
    mock_zotero.item_template.side_effect = lambda *a, **kw: {"itemType": "webpage"}
    mock_zotero.create_items.return_value = {"successful": {"0": {"key": "K"}}, "failed": {}}

    rules = RoutingRules(
        default_collection="MAIN",
        routes=[
            RoutingRule({"tag": "biosketch"}, "BIO"),
        ],
    )
    client = ZoteroClient(group_id="123", api_key="key")
    citations = [
        Citation(type=CitationType.URL, value="https://a.example"),
        Citation(type=CitationType.URL, value="https://b.example", tags=["biosketch"]),
    ]

    _ = client.push_items(citations, rules=rules)

    # Every citation was created with its resolved collection in the payload
    dests = sorted(
        call.args[0][0]["collections"][0]
        for call in mock_zotero.create_items.call_args_list
    )
    assert dests == ["BIO", "MAIN"]
    mock_zotero.addto_collection.assert_not_called()


@pytest.mark.ai_generated
def test_push_items_exit_status_captures_failures(mock_zotero) -> None:
    """A failed item ends up in result['failed'] and does not raise."""
    mock_zotero.items.return_value = []
    mock_zotero.item_template.return_value = {"itemType": "webpage"}
    # Zotero refused to create the item
    mock_zotero.create_items.return_value = {
        "successful": {},
        "failed": {"0": {"code": 400, "message": "bad"}},
    }

    client = ZoteroClient(group_id="123", api_key="key")
    citations = [Citation(type=CitationType.URL, value="https://a.example")]

    result = client.push_items(citations)

    assert result["added"] == []
    assert result["failed"] == citations


# ---------------------------------------------------------------------------
# Citation dataclass tag/collection fields
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
def test_citation_to_dict_includes_routing_fields() -> None:
    c = Citation(
        type=CitationType.DOI,
        value="10.1/x",
        collection="ABCD",
        tags=["biosketch", "review"],
    )
    d = c.to_dict()
    assert d["collection"] == "ABCD"
    assert d["tags"] == ["biosketch", "review"]


@pytest.mark.ai_generated
def test_citation_to_dict_omits_empty_routing_fields() -> None:
    c = Citation(type=CitationType.DOI, value="10.1/x")
    d = c.to_dict()
    assert "collection" not in d
    assert "tags" not in d


# ---------------------------------------------------------------------------
# resolve_library_from_key
# ---------------------------------------------------------------------------


def _mock_keys_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.status = 200
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_single_group(mock_urlopen) -> None:
    """Exactly one accessible group → picked automatically."""
    mock_urlopen.return_value = _mock_keys_response(
        {
            "userID": 42,
            "access": {
                "user": {"library": False},
                "groups": {"5111637": {"library": True}},
            },
        }
    )
    lib_id, mode = resolve_library_from_key("k")
    assert lib_id == "5111637"
    assert mode == "group"


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_only_user(mock_urlopen) -> None:
    """No groups, only user library accessible."""
    mock_urlopen.return_value = _mock_keys_response(
        {
            "userID": 42,
            "access": {
                "user": {"library": True},
                "groups": {},
            },
        }
    )
    lib_id, mode = resolve_library_from_key("k")
    assert lib_id == "42"
    assert mode == "personal"


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_ignores_all_pseudo_group(mock_urlopen) -> None:
    """The Zotero 'all' pseudo-group is ignored."""
    mock_urlopen.return_value = _mock_keys_response(
        {
            "userID": 42,
            "access": {
                "user": {"library": False},
                "groups": {
                    "all": {"library": True},  # pseudo
                    "5111637": {"library": True},
                },
            },
        }
    )
    lib_id, mode = resolve_library_from_key("k")
    assert lib_id == "5111637"
    assert mode == "group"


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_ambiguous_no_hint(mock_urlopen) -> None:
    """Multiple libraries without a hint → LibraryResolutionError with listing."""
    mock_urlopen.return_value = _mock_keys_response(
        {
            "userID": 42,
            "access": {
                "user": {"library": True},
                "groups": {
                    "5111637": {"library": True},
                    "1000000": {"library": True},
                },
            },
        }
    )
    with pytest.raises(LibraryResolutionError, match="Multiple accessible"):
        resolve_library_from_key("k")


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_ambiguous_with_hint(mock_urlopen) -> None:
    """Collection hint probes each group and picks the matching one."""
    import urllib.error

    keys_resp = _mock_keys_response(
        {
            "userID": 42,
            "access": {
                "user": {"library": False},
                "groups": {
                    "AAA": {"library": True},
                    "BBB": {"library": True},
                },
            },
        }
    )
    # First group probe → 404; second → 200.
    probe_hit = MagicMock()
    probe_hit.status = 200
    probe_hit.read.return_value = b"{}"
    probe_hit.__enter__.return_value = probe_hit
    probe_hit.__exit__.return_value = False

    mock_urlopen.side_effect = [
        keys_resp,
        urllib.error.HTTPError("url", 404, "Not Found", {}, None),
        probe_hit,
    ]

    lib_id, mode = resolve_library_from_key("k", collection_hint="XYZ")
    assert (lib_id, mode) == ("BBB", "group")


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_hint_not_found(mock_urlopen) -> None:
    """No group contains the hinted collection → informative error."""
    import urllib.error

    mock_urlopen.side_effect = [
        _mock_keys_response(
            {
                "userID": 42,
                "access": {
                    "user": {"library": False},
                    "groups": {
                        "AAA": {"library": True},
                        "BBB": {"library": True},
                    },
                },
            }
        ),
        urllib.error.HTTPError("url", 404, "Not Found", {}, None),
        urllib.error.HTTPError("url", 404, "Not Found", {}, None),
    ]

    with pytest.raises(LibraryResolutionError, match="not found in any"):
        resolve_library_from_key("k", collection_hint="ZZZ")


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_resolve_library_no_access(mock_urlopen) -> None:
    mock_urlopen.return_value = _mock_keys_response(
        {"userID": 42, "access": {"user": {"library": False}, "groups": {}}}
    )
    with pytest.raises(LibraryResolutionError, match="no library access"):
        resolve_library_from_key("k")


# ---------------------------------------------------------------------------
# Collection tree / per-collection export (issue #2 follow-up)
# ---------------------------------------------------------------------------


def _mk_coll(key: str, name: str, parent: str | None = None, n: int = 0) -> dict:
    """Shape a fake pyzotero collection dict."""
    return {
        "data": {"key": key, "name": name, "parentCollection": parent or False},
        "meta": {"numItems": n},
    }


@pytest.mark.ai_generated
def test_slugify_name_slug_mode() -> None:
    assert slugify_name("BIDS and BEPs") == "bids-and-beps"
    assert slugify_name("Related / Adjacent") == "related-adjacent"
    assert slugify_name("Réseau BIDS") == "reseau-bids"


@pytest.mark.ai_generated
def test_slugify_name_preserve_mode() -> None:
    assert slugify_name("BIDS and BEPs", mode="preserve") == "BIDS and BEPs"
    # path-unsafe characters normalized to _
    assert slugify_name("a/b:c", mode="preserve") == "a_b_c"


@pytest.mark.ai_generated
def test_slugify_name_key_mode() -> None:
    assert slugify_name("anything", mode="key", key="ABC123") == "ABC123"


@pytest.mark.ai_generated
def test_slugify_name_falls_back_to_key_when_empty() -> None:
    # A name that becomes empty after slugging falls back to the key
    assert slugify_name("!!!", mode="slug", key="ABC123") == "abc123"


@pytest.mark.ai_generated
def test_slugify_name_rejects_bad_mode() -> None:
    with pytest.raises(ValueError, match="Unknown naming mode"):
        slugify_name("x", mode="ristretto")


@pytest.mark.ai_generated
def test_list_collections_builds_tree(mock_zotero) -> None:
    """A flat pyzotero response is assembled into a parent→children tree."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("AAA", "BIDS and BEPs", n=18),
        _mk_coll("BBB", "BEPs", parent="AAA", n=12),
        _mk_coll("CCC", "Related", n=8),
    ]
    client = ZoteroClient(group_id="123", api_key="key")
    tree = client.list_collections()

    assert len(tree) == 2
    names = [n.name for n in tree]
    assert names == ["BIDS and BEPs", "Related"]  # sorted
    assert len(tree[0].children) == 1
    assert tree[0].children[0].name == "BEPs"
    assert tree[0].num_items == 18


@pytest.mark.ai_generated
def test_collection_node_walk_returns_descendants() -> None:
    root = CollectionNode(key="R", name="root", parent_key=None)
    a = CollectionNode(key="A", name="a", parent_key="R")
    b = CollectionNode(key="B", name="b", parent_key="A")
    root.children.append(a)
    a.children.append(b)
    assert [n.key for n in root.walk()] == ["R", "A", "B"]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_writes_one_bib_per_toplevel(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """One .bib per top-level collection, plus a manifest."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("AAA", "BIDS and BEPs", n=2),
        _mk_coll("CCC", "Related", n=1),
    ]

    # One export response per top-level collection (both recursive, no subs)
    def _resp(text: str) -> MagicMock:
        r = MagicMock()
        r.read.return_value = text.encode("utf-8")
        r.headers = {"Total-Results": "1"}
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    mock_urlopen.side_effect = [
        _resp("@article{aaa1}\n@article{aaa2}"),
        _resp("@article{ccc1}"),
    ]

    client = ZoteroClient(group_id="123", api_key="key")
    manifest = client.export_collection_tree(
        output_dir=tmp_path, format="bibtex", naming="slug"
    )

    assert (tmp_path / "bids-and-beps.bib").exists()
    assert (tmp_path / "related.bib").exists()
    assert (tmp_path / "index.yaml").exists()

    # collectionKey filter was included on both requests
    urls = [c.args[0].full_url for c in mock_urlopen.call_args_list]
    assert any("collectionKey=AAA" in u for u in urls)
    assert any("collectionKey=CCC" in u for u in urls)

    # Manifest content
    parsed = _yaml.safe_load((tmp_path / "index.yaml").read_text())
    assert parsed == manifest
    files = {e["file"] for e in parsed["collections"]}
    assert files == {"bids-and-beps.bib", "related.bib"}


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_recursive_unions_descendant_keys(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """Recursive export ORs the collectionKey filter across descendants."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("PPP", "Parent", n=1),
        _mk_coll("QQQ", "Child", parent="PPP", n=1),
    ]

    resp = MagicMock()
    resp.read.return_value = b"@article{x}"
    resp.headers = {"Total-Results": "2"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    client = ZoteroClient(group_id="123", api_key="key")
    client.export_collection_tree(
        output_dir=tmp_path, format="bibtex", recursive=True
    )

    url = mock_urlopen.call_args[0][0].full_url
    # Both parent and child keys land in the collectionKey filter
    assert "collectionKey=PPP%2CQQQ" in url or "collectionKey=PPP,QQQ" in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_non_recursive_uses_only_own_key(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    mock_zotero.all_collections.return_value = [
        _mk_coll("PPP", "Parent", n=1),
        _mk_coll("QQQ", "Child", parent="PPP", n=1),
    ]

    resp = MagicMock()
    resp.read.return_value = b"@article{x}"
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    client = ZoteroClient(group_id="123", api_key="key")
    client.export_collection_tree(
        output_dir=tmp_path, format="bibtex", recursive=False
    )

    url = mock_urlopen.call_args[0][0].full_url
    # Only the parent's own key — no OR-union with descendants
    assert "collectionKey=PPP" in url
    assert "QQQ" not in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_skip_empty(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """Empty collections aren't written; they land in the manifest 'skipped' list."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("AAA", "Has items", n=1),
        _mk_coll("BBB", "Empty", n=0),
    ]

    def _resp(text: str, total: int) -> MagicMock:
        r = MagicMock()
        r.read.return_value = text.encode("utf-8")
        r.headers = {"Total-Results": str(total)}
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    # Fetch order is by collection name (alphabetical): "Empty" then "Has items"
    mock_urlopen.side_effect = [
        _resp("", 0),
        _resp("@article{one}", 1),
    ]

    client = ZoteroClient(group_id="123", api_key="key")
    manifest = client.export_collection_tree(
        output_dir=tmp_path, format="bibtex", skip_empty=True
    )

    assert (tmp_path / "has-items.bib").exists()
    assert not (tmp_path / "empty.bib").exists()
    assert [e["name"] for e in manifest["skipped"]] == ["Empty"]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_csljson_format(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """CSL-JSON export produces .json files with valid JSON arrays."""
    mock_zotero.all_collections.return_value = [_mk_coll("AAA", "Only", n=2)]

    r = MagicMock()
    r.read.return_value = json.dumps([{"id": "a"}, {"id": "b"}]).encode("utf-8")
    r.headers = {"Total-Results": "2"}
    r.__enter__.return_value = r
    r.__exit__.return_value = False
    mock_urlopen.return_value = r

    client = ZoteroClient(group_id="123", api_key="key")
    client.export_collection_tree(
        output_dir=tmp_path, format="csljson", skip_empty=False
    )

    out = tmp_path / "only.json"
    assert out.exists()
    parsed = json.loads(out.read_text())
    assert parsed == [{"id": "a"}, {"id": "b"}]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_slug_collision(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """When two names slug to the same stem, the loser gets the -<KEY> suffix."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("AAA", "Related", n=1),
        _mk_coll("BBB", "related!", n=1),
    ]

    def _resp() -> MagicMock:
        r = MagicMock()
        r.read.return_value = b"@article{x}"
        r.headers = {"Total-Results": "1"}
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    mock_urlopen.side_effect = [_resp(), _resp()]

    client = ZoteroClient(group_id="123", api_key="key")
    manifest = client.export_collection_tree(
        output_dir=tmp_path, format="bibtex"
    )

    files = sorted(e["file"] for e in manifest["collections"])
    # Deterministic by sort-order of collection key: AAA wins, BBB is disambiguated
    assert files == ["related-BBB.bib", "related.bib"]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
def test_export_collection_tree_under_parent(
    mock_urlopen, mock_zotero, tmp_path: Path,
) -> None:
    """When --parent is given, output units are that parent's children."""
    mock_zotero.all_collections.return_value = [
        _mk_coll("ROOT", "BIDS", n=0),
        _mk_coll("BBB", "BEPs", parent="ROOT", n=1),
        _mk_coll("CCC", "Related", parent="ROOT", n=1),
    ]

    def _resp() -> MagicMock:
        r = MagicMock()
        r.read.return_value = b"@article{x}"
        r.headers = {"Total-Results": "1"}
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    mock_urlopen.side_effect = [_resp(), _resp()]

    client = ZoteroClient(group_id="123", api_key="key")
    manifest = client.export_collection_tree(
        output_dir=tmp_path, parent_key="ROOT", format="bibtex"
    )

    files = sorted(e["file"] for e in manifest["collections"])
    assert files == ["beps.bib", "related.bib"]


@pytest.mark.ai_generated
def test_export_collection_tree_rejects_bad_format(mock_zotero, tmp_path: Path) -> None:
    client = ZoteroClient(group_id="123", api_key="key")
    with pytest.raises(ValueError, match="Unsupported export format"):
        client.export_collection_tree(output_dir=tmp_path, format="endnote")


@pytest.mark.ai_generated
def test_export_collection_tree_rejects_bad_naming(mock_zotero, tmp_path: Path) -> None:
    client = ZoteroClient(group_id="123", api_key="key")
    with pytest.raises(ValueError, match="Unknown naming mode"):
        client.export_collection_tree(output_dir=tmp_path, naming="ristretto")
