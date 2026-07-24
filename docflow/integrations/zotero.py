"""Zotero API client with deduplication and bibliography export."""

import json
import logging
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pyzotero import zotero

from docflow.config import DocflowConfig, get_zotero_api_key
from docflow.extract.citations import Citation, CitationType

logger = logging.getLogger(__name__)

ZOTERO_API_BASE = "https://api.zotero.org"
ZOTERO_EXPORT_PAGE_SIZE = 100  # Zotero cap for format=bibtex/ris responses
SUPPORTED_EXPORT_FORMATS = ("bibtex", "csljson", "ris")


class LibraryResolutionError(ValueError):
    """Raised when a Zotero library cannot be resolved from just an API key."""


def _zotero_api_get(
    path: str, api_key: str, *, allow_404: bool = False
) -> tuple[int, bytes]:
    """Low-level GET on the Zotero API.  Returns ``(status, body_bytes)``.

    When ``allow_404`` is True, a 404 response is returned as
    ``(404, b"")`` instead of raising.
    """
    url = f"{ZOTERO_API_BASE}{path}"
    req = urllib.request.Request(url)
    req.add_header("Zotero-API-Version", "3")
    req.add_header("Authorization", f"Bearer {api_key}")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # nosec B310
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        if allow_404 and e.code == 404:
            return 404, b""
        raise


def resolve_library_from_key(
    api_key: str,
    collection_hint: str | None = None,
) -> tuple[str, str]:
    """Return ``(library_id, mode)`` given only a Zotero API key.

    Queries ``/keys/current`` to enumerate accessible libraries and
    picks one:

      * If exactly one library is accessible (user or one group), use it.
      * If multiple groups are accessible and ``collection_hint`` is given,
        probe each group for that collection and pick the group that
        contains it.
      * Otherwise raise ``LibraryResolutionError`` listing the accessible
        libraries so the caller can set ``ZOTERO_GROUP_ID`` explicitly.

    ``mode`` is ``"group"`` for a group library or ``"personal"`` for the
    user library; ``library_id`` is the group ID or user ID respectively.
    """
    status, body = _zotero_api_get("/keys/current", api_key)
    info = json.loads(body.decode("utf-8"))
    access = info.get("access") or {}
    user_id = info.get("userID")

    user_accessible = bool(
        (access.get("user") or {}).get("library")
    ) and user_id is not None

    # 'all' is a pseudo-group entry that Zotero includes; skip it.
    group_ids = sorted(
        gid
        for gid, perms in (access.get("groups") or {}).items()
        if gid != "all" and (perms or {}).get("library")
    )

    candidates: list[tuple[str, str]] = []
    if user_accessible:
        candidates.append((str(user_id), "personal"))
    candidates.extend((gid, "group") for gid in group_ids)

    if not candidates:
        raise LibraryResolutionError(
            "Zotero API key grants no library access"
        )
    if len(candidates) == 1:
        return candidates[0]

    # Ambiguous: try disambiguating via the collection hint.
    if collection_hint:
        matches: list[tuple[str, str]] = []
        for lib_id, mode in candidates:
            path = (
                f"/groups/{lib_id}/collections/{collection_hint}"
                if mode == "group"
                else f"/users/{lib_id}/collections/{collection_hint}"
            )
            status, _ = _zotero_api_get(path, api_key, allow_404=True)
            if status == 200:
                matches.append((lib_id, mode))
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            listing = ", ".join(f"{m[1]}:{m[0]}" for m in matches)
            raise LibraryResolutionError(
                f"Collection {collection_hint!r} exists in multiple accessible "
                f"libraries ({listing}); set ZOTERO_GROUP_ID to disambiguate"
            )
        raise LibraryResolutionError(
            f"Collection {collection_hint!r} not found in any accessible library "
            f"({', '.join(f'{m[1]}:{m[0]}' for m in candidates)}); "
            f"check the collection key or set ZOTERO_GROUP_ID"
        )

    listing = ", ".join(f"{m[1]}:{m[0]}" for m in candidates)
    raise LibraryResolutionError(
        f"Multiple accessible Zotero libraries ({listing}); "
        f"set ZOTERO_GROUP_ID (or pass --collection to auto-detect from the "
        f"collection's group)"
    )


class RouteMatchError(ValueError):
    """Raised when a routing rules file is malformed."""


class RoutingRule:
    """One collection-routing rule loaded from a rules YAML file.

    Match predicates supported: ``tag`` (citation has this tag) and
    ``doi_prefix`` (DOI-typed citation whose value starts with the prefix).
    """

    def __init__(self, match: dict[str, Any], collection: str):
        self.match = dict(match)
        self.collection = collection

    def matches(self, citation: Citation) -> bool:
        if "tag" in self.match:
            if self.match["tag"] not in (citation.tags or []):
                return False
        if "doi_prefix" in self.match:
            if citation.type not in (
                CitationType.DOI,
                CitationType.BIORXIV,
                CitationType.MEDRXIV,
            ):
                return False
            if not citation.value.startswith(self.match["doi_prefix"]):
                return False
        # An empty match dict never matches (avoids accidental catch-all).
        return bool(self.match)


class RoutingRules:
    """A parsed --rules YAML for ``docflow zotero push``."""

    def __init__(
        self,
        default_collection: str | None = None,
        routes: list[RoutingRule] | None = None,
    ):
        self.default_collection = default_collection
        self.routes: list[RoutingRule] = list(routes or [])

    @classmethod
    def from_file(cls, path: Path) -> "RoutingRules":
        """Load routing rules from a YAML file."""
        data = yaml.safe_load(path.read_text()) or {}
        if not isinstance(data, dict):
            raise RouteMatchError(
                f"Routing rules must be a mapping at top level, got {type(data).__name__}"
            )
        routes: list[RoutingRule] = []
        for i, entry in enumerate(data.get("routes") or []):
            if not isinstance(entry, dict):
                raise RouteMatchError(f"routes[{i}] must be a mapping")
            match = entry.get("match")
            coll = entry.get("collection")
            if not isinstance(match, dict) or not match:
                raise RouteMatchError(f"routes[{i}] requires a non-empty 'match'")
            if not isinstance(coll, str) or not coll:
                raise RouteMatchError(f"routes[{i}] requires a 'collection' string")
            routes.append(RoutingRule(match=match, collection=coll))
        default_coll = data.get("default_collection")
        if default_coll is not None and not isinstance(default_coll, str):
            raise RouteMatchError("default_collection must be a string if provided")
        return cls(default_collection=default_coll, routes=routes)


# --- Collection tree / per-collection export ------------------------------

SUPPORTED_NAMING_SCHEMES = ("slug", "preserve", "key")
FILE_EXTENSIONS = {"bibtex": "bib", "csljson": "json", "ris": "ris"}
# Zotero HTTP query strings should stay well under browser/server limits;
# fall back to per-collection fetches if the OR-union grows past this.
COLLECTION_KEY_FILTER_LIMIT = 1800


@dataclass
class CollectionNode:
    """One node in the Zotero collection tree."""

    key: str
    name: str
    parent_key: str | None
    num_items: int = 0
    children: list["CollectionNode"] = field(default_factory=list)

    def walk(self) -> "list[CollectionNode]":
        """Return this node and every descendant (pre-order)."""
        acc = [self]
        for child in self.children:
            acc.extend(child.walk())
        return acc


def slugify_name(name: str, mode: str = "slug", key: str = "") -> str:
    """Turn a Zotero collection name into a safe filename stem.

    Modes:
      * ``slug`` (default) — lowercase, strip diacritics, non-alnum → ``-``
      * ``preserve`` — keep case, replace path-unsafe chars with ``_``
      * ``key`` — return the collection key verbatim
    """
    if mode == "key":
        return key
    if mode == "preserve":
        # Replace any character that would confuse a filesystem with '_'
        return re.sub(r'[\x00-\x1f/\\:*?"<>|]+', "_", name).strip() or key
    if mode == "slug":
        norm = unicodedata.normalize("NFKD", name)
        ascii_only = "".join(c for c in norm if not unicodedata.combining(c))
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-").lower()
        return slug or key.lower()
    raise ValueError(
        f"Unknown naming mode {mode!r}; expected one of {SUPPORTED_NAMING_SCHEMES}"
    )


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
            collection_key: Optional Zotero collection key.  If any citation
                carries a non-None ``collection`` attribute, that per-citation
                value takes precedence for that citation.

        Returns:
            Dictionary with 'new', 'existing', and 'failed' citation lists
        """
        result: dict[str, list[Citation]] = {
            "new": [],
            "existing": [],
            "failed": [],
        }

        # Cache existing-DOI lookup by (resolved) collection scope so we don't
        # refetch on every citation when routing spreads them across
        # different collections.
        doi_cache: dict[str | None, set[str]] = {}

        def _dois_for(scope: str | None) -> set[str]:
            if scope in doi_cache:
                return doi_cache[scope]
            if scope:
                existing = self.zot.collection_items(scope)
            else:
                existing = self.zot.items()
            dois: set[str] = set()
            for item in existing:
                doi = item["data"].get("DOI")
                if doi:
                    dois.add(self._normalize_doi(doi))
            doi_cache[scope] = dois
            return dois

        # Check each citation
        for citation in citations:
            scope = citation.collection or collection_key
            existing_dois = _dois_for(scope)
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
        rules: "RoutingRules | None" = None,
    ) -> dict[str, Any]:
        """Push citations to Zotero with deduplication.

        Args:
            citations: List of Citation objects
            collection_key: Optional default Zotero collection key
            dry_run: If True, don't actually push (preview only)
            rules: Optional routing rules; per-citation ``collection`` on the
                Citation itself always takes highest precedence.

        Returns:
            Dictionary with 'added', 'skipped', and 'failed' results
        """
        # Resolve the destination collection for every citation up front so
        # deduplication and reporting operate on the resolved values.
        resolved = [(c, self._resolve_collection(c, collection_key, rules))
                    for c in citations]
        for c, coll in resolved:
            c.collection = coll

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
                    # Assign collection at creation time — Zotero item data
                    # accepts a ``collections`` array, avoiding a separate
                    # addto_collection call (which needs key/version from the
                    # server response).
                    dest = citation.collection
                    if dest:
                        existing = list(item.get("collections") or [])
                        if dest not in existing:
                            existing.append(dest)
                        item["collections"] = existing

                    resp = self.zot.create_items([item])
                    if not resp.get("successful"):
                        result["failed"].append(citation)
                        logger.warning(
                            f"Zotero rejected item for {citation.value}: {resp.get('failed')}"
                        )
                        continue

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

    @staticmethod
    def _resolve_collection(
        citation: Citation,
        default_collection: str | None,
        rules: "RoutingRules | None",
    ) -> str | None:
        """Resolve destination collection for a citation.

        Precedence (highest first):
          1. Explicit ``citation.collection``
          2. First matching rule in ``rules.routes``
          3. ``rules.default_collection``
          4. ``default_collection`` (CLI flag)
          5. ``None``
        """
        if citation.collection:
            return citation.collection
        if rules is not None:
            for route in rules.routes:
                if route.matches(citation):
                    return route.collection
            if rules.default_collection:
                return rules.default_collection
        return default_collection

    def export_bibtex(
        self,
        collection_key: str | None = None,
        output_path: Path | None = None,
        format: str = "bibtex",
    ) -> str:
        """Export library or collection in the requested citation format.

        Talks to the Zotero HTTP API directly so that pagination (Zotero
        caps ``format=bibtex``/``ris`` responses at 100 items) and
        non-JSON formats can be handled uniformly.

        Args:
            collection_key: Zotero collection key.  If ``None``, exports the
                whole library (group or user, per the client mode).
            output_path: Optional path to write output.
            format: Export format – one of ``bibtex``, ``csljson``, ``ris``.

        Returns:
            The exported bibliography as a string.  For ``csljson`` the
            string is a JSON array (pretty-printed).

        Raises:
            ValueError: If the format is unsupported or the API call fails.
        """
        if format not in SUPPORTED_EXPORT_FORMATS:
            raise ValueError(
                f"Unsupported export format {format!r}; "
                f"expected one of {SUPPORTED_EXPORT_FORMATS}"
            )

        endpoint = self._items_endpoint(collection_key)
        try:
            pages = list(self._paginated_export(endpoint, format))
        except (urllib.error.HTTPError, urllib.error.URLError) as e:
            raise ValueError(f"Failed to export from Zotero: {e}") from e

        if format == "csljson":
            merged: list[Any] = []
            for page in pages:
                merged.extend(json.loads(page) if page else [])
            result = json.dumps(merged, indent=2, ensure_ascii=False)
        else:
            # bibtex / ris are plain text; concatenate with a blank line
            # between pages so entries near a page boundary stay separated.
            non_empty = [p.strip() for p in pages if p and p.strip()]
            result = "\n\n".join(non_empty) + ("\n" if non_empty else "")

        if output_path:
            output_path.write_text(result)
            logger.info(
                "Exported %s: %d bytes to %s",
                format,
                len(result),
                output_path,
            )

        return result

    def _items_endpoint(self, collection_key: str | None) -> str:
        """Build the Zotero API endpoint for items or collection items."""
        library_type = "groups" if self.mode == "group" else "users"
        library_id = self.group_id or "self"
        if collection_key:
            return f"/{library_type}/{library_id}/collections/{collection_key}/items"
        return f"/{library_type}/{library_id}/items"

    def _paginated_export(
        self,
        endpoint: str,
        format: str,
        extra_params: dict[str, str] | None = None,
    ) -> Any:
        """Yield successive pages of raw text for a Zotero export endpoint.

        Uses ``start``/``limit`` pagination.  Stops when a page returns
        fewer than ``ZOTERO_EXPORT_PAGE_SIZE`` items — measured via the
        ``Total-Results`` response header.

        ``extra_params`` is merged into the query string; used e.g. to
        pass a ``collectionKey=A,B,C`` filter when exporting a
        collection tree.
        """
        start = 0
        total: int | None = None
        while True:
            params = {
                "format": format,
                "limit": str(ZOTERO_EXPORT_PAGE_SIZE),
                "start": str(start),
            }
            if extra_params:
                params.update(extra_params)
            url = (
                f"{ZOTERO_API_BASE}{endpoint}?"
                + urllib.parse.urlencode(params)
            )
            req = urllib.request.Request(url)
            req.add_header("Zotero-API-Version", "3")
            req.add_header("Authorization", f"Bearer {self.api_key}")
            logger.debug("Zotero GET %s", url)
            with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310
                body_bytes = resp.read()
                headers = resp.headers
            body = body_bytes.decode("utf-8")
            yield body

            if total is None:
                try:
                    total = int(headers.get("Total-Results", "0"))
                except (TypeError, ValueError):
                    total = 0
                logger.debug("Zotero export: Total-Results=%s", total)

            start += ZOTERO_EXPORT_PAGE_SIZE
            if total <= 0 or start >= total:
                return

    # --- Collection tree / per-collection export --------------------------

    def list_collections(
        self, parent_key: str | None = None
    ) -> list[CollectionNode]:
        """Return the collection tree rooted at ``parent_key``.

        ``parent_key=None`` returns the top-level tree; a specific key
        returns the subtree headed by that collection.  Uses pyzotero's
        ``all_collections`` under the hood.
        """
        raw = self.zot.all_collections(collid=parent_key)
        by_key: dict[str, CollectionNode] = {}
        for row in raw:
            data = row.get("data") or {}
            key = data.get("key") or row.get("key")
            if not key:
                continue
            by_key[key] = CollectionNode(
                key=key,
                name=data.get("name", key),
                parent_key=data.get("parentCollection") or None,
                num_items=(row.get("meta") or {}).get("numItems", 0),
            )

        roots: list[CollectionNode] = []
        for node in by_key.values():
            if node.parent_key and node.parent_key in by_key:
                by_key[node.parent_key].children.append(node)
            elif parent_key is None or node.key == parent_key:
                roots.append(node)
        # If parent_key was given, only return that node (with descendants)
        if parent_key and parent_key in by_key:
            return [by_key[parent_key]]
        # Stable ordering by name for reproducible manifests
        for node in by_key.values():
            node.children.sort(key=lambda c: c.name.lower())
        roots.sort(key=lambda n: n.name.lower())
        return roots

    def export_collection_tree(
        self,
        output_dir: Path,
        parent_key: str | None = None,
        format: str = "bibtex",
        naming: str = "slug",
        recursive: bool = True,
        skip_empty: bool = True,
        manifest_path: Path | None = None,
    ) -> dict[str, Any]:
        """Write one bibliography per top-level collection under ``parent_key``.

        Returns the manifest dict (also written to ``manifest_path`` /
        ``<output_dir>/index.yaml`` when applicable).
        """
        if format not in SUPPORTED_EXPORT_FORMATS:
            raise ValueError(
                f"Unsupported export format {format!r}; "
                f"expected one of {SUPPORTED_EXPORT_FORMATS}"
            )
        if naming not in SUPPORTED_NAMING_SCHEMES:
            raise ValueError(
                f"Unknown naming mode {naming!r}; "
                f"expected one of {SUPPORTED_NAMING_SCHEMES}"
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        ext = FILE_EXTENSIONS[format]
        tree = self.list_collections(parent_key=parent_key)
        # "Output units": children of parent_key (or roots if None).
        # If parent_key names a single collection, use *its* children as
        # units so the user gets one .bib per subcollection under it.
        if parent_key and tree:
            output_units = list(tree[0].children)
        else:
            output_units = list(tree)

        # Deterministic filename assignment with collision resolution
        planned: list[tuple[CollectionNode, str, list[str]]] = []
        used_stems: dict[str, str] = {}  # stem → owning collection key
        for node in sorted(output_units, key=lambda n: n.key):
            descendants = [n.key for n in node.walk()] if recursive else [node.key]
            stem = slugify_name(node.name, naming, key=node.key)
            if stem in used_stems and used_stems[stem] != node.key:
                stem = f"{stem}-{node.key}"
                logger.warning(
                    "Filename collision for collection %r (key=%s); "
                    "wrote %s to disambiguate",
                    node.name, node.key, f"{stem}.{ext}",
                )
            used_stems[stem] = node.key
            planned.append((node, stem, descendants))

        # Sort back to name-order for stable manifest output
        planned.sort(key=lambda t: t[0].name.lower())

        collections_out: list[dict[str, Any]] = []
        skipped_out: list[dict[str, Any]] = []
        endpoint = self._items_endpoint(None)  # library-wide; filter by collectionKey
        for node, stem, descendants in planned:
            content, count = self._fetch_collection_export(
                endpoint, format, descendants
            )
            if skip_empty and count == 0:
                skipped_out.append({
                    "key": node.key, "name": node.name, "reason": "empty",
                })
                continue
            fname = f"{stem}.{ext}"
            (output_dir / fname).write_text(content)
            collections_out.append({
                "key": node.key,
                "name": node.name,
                "file": fname,
                "item_count": count,
                "recursive": recursive,
                "descendant_keys": descendants if recursive else [node.key],
            })

        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "library": {"id": self.group_id, "mode": self.mode},
            "parent_key": parent_key,
            "format": format,
            "naming": naming,
            "recursive": recursive,
            "collections": collections_out,
            "skipped": skipped_out,
        }
        mpath = manifest_path or (output_dir / "index.yaml")
        mpath.write_text(yaml.safe_dump(manifest, sort_keys=False))
        logger.info(
            "Wrote %d bibliograph%s + manifest to %s",
            len(collections_out),
            "y" if len(collections_out) == 1 else "ies",
            output_dir,
        )
        return manifest

    def _fetch_collection_export(
        self,
        endpoint: str,
        format: str,
        collection_keys: list[str],
    ) -> tuple[str, int]:
        """Fetch and merge exported items across ``collection_keys``.

        Returns ``(text_content, item_count)``.  Uses the Zotero
        ``collectionKey=A,B,C`` filter in one request when the query
        stays under ``COLLECTION_KEY_FILTER_LIMIT``; otherwise falls
        back to per-collection fetches with client-side dedup by item
        key (for CSL-JSON) or raw concatenation (for text formats,
        where dedup would require BibTeX parsing).
        """
        joined = ",".join(collection_keys)
        if len(joined) <= COLLECTION_KEY_FILTER_LIMIT:
            pages = list(self._paginated_export(
                endpoint, format, extra_params={"collectionKey": joined}
            ))
            return self._assemble_pages(pages, format)

        # Fallback: per-collection, dedup on the client side
        all_pages: list[str] = []
        seen: set[str] = set()
        for key in collection_keys:
            pages = list(self._paginated_export(
                endpoint, format, extra_params={"collectionKey": key}
            ))
            text, _ = self._assemble_pages(pages, format)
            if format == "csljson":
                arr = json.loads(text) if text else []
                new = [e for e in arr if e.get("id") and e["id"] not in seen]
                seen.update(e["id"] for e in new if e.get("id"))
                if new:
                    all_pages.append(json.dumps(new))
            elif text.strip():
                all_pages.append(text)
        return self._assemble_pages(all_pages, format)

    @staticmethod
    def _assemble_pages(pages: list[str], format: str) -> tuple[str, int]:
        """Combine paginated pages into a single string; report item count."""
        if format == "csljson":
            merged: list[Any] = []
            for page in pages:
                if page:
                    merged.extend(json.loads(page))
            return (
                json.dumps(merged, indent=2, ensure_ascii=False) if merged else "",
                len(merged),
            )
        non_empty = [p.strip() for p in pages if p and p.strip()]
        text = ("\n\n".join(non_empty) + "\n") if non_empty else ""
        # Best-effort record count: @entries for bibtex, "TY  -" starts for ris
        if format == "bibtex":
            count = len(re.findall(r"^@\w+\s*[{(]", text, flags=re.MULTILINE))
        else:  # ris
            count = len(re.findall(r"^TY\s{2}-", text, flags=re.MULTILINE))
        return text, count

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
