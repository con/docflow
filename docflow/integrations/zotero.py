"""Zotero API client with deduplication and bibliography export."""

import json
import logging
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pyzotero import zotero

from docflow.config import DocflowConfig, get_zotero_api_key
from docflow.extract.citations import Citation, CitationType

logger = logging.getLogger(__name__)


class ZoteroClient:
    """Client for Zotero API with deduplication and batch operations."""

    def __init__(
        self,
        group_id: str | None = None,
        api_key: str | None = None,
        mode: str = "group",
    ):
        """Initialize Zotero client.

        Args:
            group_id: Zotero group ID (for group mode)
            api_key: Zotero API key
            mode: 'group' or 'personal'

        Raises:
            ValueError: If required parameters missing
        """
        if not api_key:
            raise ValueError("Zotero API key is required")

        if mode == "group" and not group_id:
            raise ValueError("group_id required for group mode")

        self.mode = mode
        self.group_id = group_id
        self.api_key = api_key

        # Initialize pyzotero client
        if mode == "group":
            self.zot = zotero.Zotero(group_id, "group", api_key)
        else:
            # For personal library, group_id is actually the user ID
            user_id = group_id or "self"
            self.zot = zotero.Zotero(user_id, "user", api_key)

    @classmethod
    def from_config(cls, config: DocflowConfig) -> "ZoteroClient":
        """Create ZoteroClient from configuration.

        Args:
            config: DocflowConfig object

        Returns:
            ZoteroClient instance

        Raises:
            ValueError: If Zotero not configured
        """
        if not config.zotero:
            raise ValueError("Zotero not configured in config.yaml")

        api_key = get_zotero_api_key(config)
        if not api_key:
            raise ValueError(
                f"Zotero API key not found in environment variable "
                f"{config.zotero.api_key_env}"
            )

        return cls(
            group_id=config.zotero.group_id,
            api_key=api_key,
            mode=config.zotero.mode,
        )

    def check_items(
        self,
        citations: list[Citation],
        collection_key: str | None = None,
    ) -> dict[str, list[Citation]]:
        """Check which citations already exist (dry-run).

        Args:
            citations: List of Citation objects
            collection_key: Optional Zotero collection key

        Returns:
            Dictionary with 'new', 'existing', and 'failed' citation lists
        """
        result: dict[str, list[Citation]] = {
            "new": [],
            "existing": [],
            "failed": [],
        }

        # Get existing items in the library/collection
        if collection_key:
            existing_items = self.zot.collection_items(collection_key)
        else:
            existing_items = self.zot.items()

        # Build set of existing DOIs for quick lookup
        existing_dois = set()
        for item in existing_items:
            doi = item["data"].get("DOI")
            if doi:
                # Normalize DOI for comparison
                normalized = self._normalize_doi(doi)
                existing_dois.add(normalized)

        # Check each citation
        for citation in citations:
            if citation.type in (CitationType.DOI, CitationType.BIORXIV):
                normalized = citation.normalize()
                if normalized in existing_dois:
                    result["existing"].append(citation)
                else:
                    result["new"].append(citation)
            elif citation.type == CitationType.ARXIV:
                # Check if arXiv ID exists in any item
                # This is less reliable than DOI checking
                result["new"].append(citation)
            else:
                # URLs and PMIDs - can't reliably check
                result["new"].append(citation)

        return result

    def push_items(
        self,
        citations: list[Citation],
        collection_key: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Push citations to Zotero with deduplication.

        Args:
            citations: List of Citation objects
            collection_key: Optional Zotero collection key
            dry_run: If True, don't actually push (preview only)

        Returns:
            Dictionary with 'added', 'skipped', and 'failed' results
        """
        if dry_run:
            logger.info("DRY RUN - No changes will be made")
            return self.check_items(citations, collection_key)

        result: dict[str, list[Citation]] = {
            "added": [],
            "skipped": [],
            "failed": [],
        }

        # Check what's new first
        check_result = self.check_items(citations, collection_key)

        # Only push new items
        for citation in check_result["new"]:
            try:
                item = self._create_item_from_citation(citation)
                if item:
                    # Create item in Zotero
                    resp = self.zot.create_items([item])

                    # Add to collection if specified
                    if collection_key and resp["successful"]:
                        self.zot.addto_collection(collection_key, item)

                    result["added"].append(citation)
                    logger.info(f"Added: {citation.type.value} {citation.value}")
                else:
                    result["failed"].append(citation)
                    logger.warning(f"Failed to create item: {citation.value}")
            except Exception as e:
                result["failed"].append(citation)
                logger.error(f"Error adding {citation.value}: {e}")

        result["skipped"] = check_result["existing"]

        return result

    def export_bibtex(
        self,
        collection_key: str,
        output_path: Path | None = None,
    ) -> str:
        """Export collection to BibTeX format.

        Args:
            collection_key: Zotero collection key
            output_path: Optional path to write output

        Returns:
            BibTeX string

        Raises:
            ValueError: If collection not found
        """
        try:
            # Get items in collection
            items = self.zot.collection_items(collection_key)

            if not items:
                logger.warning(f"No items found in collection {collection_key}")
                return ""

            # Get BibTeX export
            # pyzotero doesn't have direct BibTeX export, so we use the API
            bibtex: str = self.zot.collection_items(  # type: ignore[assignment]
                collection_key, format="bibtex"
            )

            if output_path:
                output_path.write_text(bibtex)
                logger.info(f"Exported {len(items)} items to {output_path}")

            return bibtex

        except Exception as e:
            raise ValueError(f"Failed to export collection: {e}")

    def _create_item_from_citation(self, citation: Citation) -> dict[str, Any] | None:
        """Create Zotero item from citation.

        Args:
            citation: Citation object

        Returns:
            Zotero item dict, or None if creation fails
        """
        if citation.type in (CitationType.DOI, CitationType.BIORXIV):
            # Fetch metadata from CrossRef
            metadata = self._fetch_crossref_metadata(citation.value)
            if metadata:
                return self._crossref_to_zotero_item(metadata, citation.value)

        elif citation.type == CitationType.ARXIV:
            # Create basic arXiv item
            item: dict[str, Any] = self.zot.item_template("preprint")  # type: ignore[assignment]
            item["title"] = f"arXiv:{citation.value}"
            item["url"] = f"https://arxiv.org/abs/{citation.value}"
            return item

        elif citation.type == CitationType.PMID:
            # Create basic PMID item
            item = self.zot.item_template("journalArticle")  # type: ignore[assignment]
            item["title"] = f"PMID:{citation.value}"
            item["extra"] = f"PMID: {citation.value}"
            return item

        elif citation.type == CitationType.URL:
            # Create webpage item
            item = self.zot.item_template("webpage")  # type: ignore[assignment]
            item["title"] = citation.value
            item["url"] = citation.value
            return item

        return None

    def _fetch_crossref_metadata(self, doi: str) -> dict[str, Any] | None:
        """Fetch metadata from CrossRef for a DOI.

        Args:
            doi: DOI string

        Returns:
            CSL-JSON metadata dictionary, or None if fetch fails
        """
        # Clean up bioRxiv/medRxiv version suffixes (.v1, .v2, etc.)
        original_doi = doi
        if doi.startswith("10.1101/"):  # bioRxiv/medRxiv prefix
            doi = re.sub(r"\.v\d+$", "", doi)
            if doi != original_doi:
                logger.debug(f"Stripped bioRxiv version: {original_doi} → {doi}")

        # Use CrossRef content negotiation to get CSL-JSON
        url = f"https://doi.org/{doi}"

        try:
            req = urllib.request.Request(url)
            req.add_header("Accept", "application/vnd.citationstyles.csl+json")

            logger.debug(f"Fetching metadata from CrossRef for DOI: {doi}")

            with urllib.request.urlopen(req, timeout=10) as response:
                metadata: dict[str, Any] = json.loads(response.read().decode("utf-8"))

            # Use the original DOI (with version) in the metadata
            metadata["DOI"] = original_doi

            return metadata

        except urllib.error.HTTPError as e:
            logger.error(f"HTTP error fetching DOI {doi}: {e.code} {e.reason}")
            return None
        except urllib.error.URLError as e:
            logger.error(f"URL error fetching DOI {doi}: {e.reason}")
            return None
        except Exception as e:
            logger.error(f"Error fetching DOI {doi}: {e}")
            return None

    def _crossref_to_zotero_item(
        self, metadata: dict[str, Any], doi: str
    ) -> dict[str, Any]:
        """Convert CrossRef CSL-JSON metadata to Zotero item format.

        Args:
            metadata: CSL-JSON metadata from CrossRef
            doi: The DOI string

        Returns:
            Zotero item dict
        """
        # Determine item type (map CSL type to Zotero type)
        csl_type = metadata.get("type", "article-journal")

        # Map common CSL types to Zotero types
        type_map = {
            "article-journal": "journalArticle",
            "article": "journalArticle",
            "paper-conference": "conferencePaper",
            "chapter": "bookSection",
            "book": "book",
            "report": "report",
            "thesis": "thesis",
            "preprint": "preprint",
        }

        zotero_type = type_map.get(csl_type, "journalArticle")
        item: dict[str, Any] = self.zot.item_template(zotero_type)  # type: ignore[assignment]

        # Title - handle both string and list formats
        title = metadata.get("title")
        if isinstance(title, list) and title:
            item["title"] = title[0]
        elif isinstance(title, str):
            item["title"] = title
        else:
            item["title"] = f"DOI: {doi}"

        # DOI - use from metadata which preserves bioRxiv version suffixes
        item["DOI"] = metadata.get("DOI", doi)

        # Authors
        authors = metadata.get("author", [])
        creators = []
        for author in authors:
            creator = {
                "creatorType": "author",
                "firstName": author.get("given", ""),
                "lastName": author.get("family", ""),
            }
            creators.append(creator)
        if creators:
            item["creators"] = creators

        # Journal/publication info
        if "container-title" in metadata:
            container = metadata["container-title"]
            if isinstance(container, list) and container:
                item["publicationTitle"] = container[0]
            elif isinstance(container, str):
                item["publicationTitle"] = container

        # Volume, issue, pages
        if "volume" in metadata:
            item["volume"] = str(metadata["volume"])
        if "issue" in metadata:
            item["issue"] = str(metadata["issue"])
        if "page" in metadata:
            item["pages"] = metadata["page"]

        # Date
        date_parts = []
        if "published-print" in metadata:
            date_parts = metadata["published-print"].get("date-parts", [[]])[0]
        elif "published-online" in metadata:
            date_parts = metadata["published-online"].get("date-parts", [[]])[0]
        elif "issued" in metadata:
            date_parts = metadata["issued"].get("date-parts", [[]])[0]

        if date_parts:
            if len(date_parts) >= 1:
                item["date"] = str(date_parts[0])  # Year
            if len(date_parts) >= 2:
                item["date"] = f"{date_parts[0]}-{date_parts[1]:02d}"  # Year-Month
            if len(date_parts) >= 3:
                item["date"] = (
                    f"{date_parts[0]}-{date_parts[1]:02d}-{date_parts[2]:02d}"
                )

        # Abstract
        if "abstract" in metadata:
            item["abstractNote"] = metadata["abstract"]

        # URL
        if "URL" in metadata:
            item["url"] = metadata["URL"]

        return item

    @staticmethod
    def _normalize_doi(doi: str) -> str:
        """Normalize DOI for comparison (strip version suffixes).

        Args:
            doi: DOI string

        Returns:
            Normalized DOI
        """
        if doi.startswith("10.1101/"):  # bioRxiv/medRxiv
            return re.sub(r"\.v\d+$", "", doi)
        return doi
