# Zotero: export subcollections as individual `.bib` files

**Follows**: [`zotero-export-and-routing.md`](./zotero-export-and-routing.md)
**Status**: v1 implemented; several design-spec flags deferred (see
"v1 scope" below).

## v1 scope (what actually shipped)

| Piece                                                             | Shipped? | Notes                                                             |
| ----------------------------------------------------------------- | -------- | ----------------------------------------------------------------- |
| `docflow zotero list-collections [--parent] [--format]`           | ✅       | `--format text\|json\|yaml`                                       |
| `docflow zotero export-collections`                               | ✅       | Options below                                                     |
| `--parent KEY`                                                    | ✅       | Root the tree at a specific collection                            |
| `--output-dir DIR` (default `bibs/`)                              | ✅       |                                                                   |
| `--format bibtex\|csljson\|ris`                                   | ✅       |                                                                   |
| `--naming slug\|preserve\|key`                                    | ✅       | Slug: Unicode-aware NFKD strip, lowercase, non-alnum → `-`        |
| Collision resolution (append `-<KEY>` to loser)                   | ✅       | Deterministic sort by key                                         |
| `--recursive/--no-recursive`                                      | ✅       | Recursive default; ORs descendant keys via `collectionKey=A,B,C` |
| `--skip-empty/--keep-empty`                                       | ✅       | Empty collections go to `skipped:` in manifest                    |
| `--manifest PATH` (default `<output-dir>/index.yaml`)             | ✅       |                                                                   |
| Makefile: `bibs`, `bibs-list` (env-var-guarded, not in `all:`)    | ✅       |                                                                   |
| URL-length fallback (per-collection fetch + client-side dedup)    | ✅       | Kicks in above `COLLECTION_KEY_FILTER_LIMIT` (~1800 chars)        |
| `--include GLOB`/`--exclude GLOB`                                 | ⏳       | Deferred: no concrete demand yet; users can `--parent`             |
| `--parent-name NAME` resolution                                   | ⏳       | Deferred: users can grab the key via `list-collections`            |
| `--depth N > 1`                                                   | ⏳       | Deferred: v1 always emits one file per output unit (depth=1)      |
| `--dry-run` on export                                             | ⏳       | Deferred: `list-collections` already covers "just tell me what's there" |
| `--only-changed`, `--prune`, `--sleep-between`                    | ⏳       | Deferred: revisit if used-in-anger surfaces need                  |
| `zotero.bibs` config block                                        | ⏳       | Deferred: CLI flags suffice; Makefile pins them per project       |

## Motivation

The current `docflow zotero export` produces one bibliography file for
either the whole library or a single collection.  For grant proposals
that draw citations from multiple curated collections (e.g. the
[BIDS group library](https://www.zotero.org/groups/5111637/bids/library)
with top-level collections *"BIDS and BEPs"*, *"Related"*, and other
`.bib`-worthy subtrees), users want a matching `.bib` per collection so
they can:

- Cite from different collections in different papers / sections of a
  proposal (e.g. `related.bib` for the "background" section,
  `bids-and-beps.bib` for methods).
- Regenerate all `.bib` files with `make bibs`.
- Version-control the split `.bib` files under `refs/` and diff them
  meaningfully (a single monolithic `.bib` produces noisy diffs and
  hides which section changed).

Doing this by hand today requires (a) looking up each collection's key
in the Zotero web UI, (b) running `docflow zotero export
--collection KEY --output name.bib` per collection, and (c) keeping the
name↔key mapping outside the tool.  All three steps invite drift.

## Design

### CLI

New sibling subcommand to `export`:

```
docflow zotero export-collections [--parent KEY | --parent-name NAME]
                                  [--output-dir DIR]              (default: bibs/)
                                  [--depth N]                     (default: 1)
                                  [--recursive/--no-recursive]    (default: recursive)
                                  [--format bibtex|csljson|ris]   (default: bibtex)
                                  [--naming slug|preserve|key]    (default: slug)
                                  [--include GLOB]... [--exclude GLOB]...
                                  [--skip-empty/--keep-empty]     (default: --skip-empty)
                                  [--manifest PATH]               (default: bibs/index.yaml)
                                  [--dry-run]
```

`export` (single-collection) stays untouched.  This is a distinct
operation ("write N files") with different result semantics ("no
stdout, only file writes"), so folding into `export` would muddy the
existing invariant.

### Selecting the source collections

Three orthogonal knobs:

1. **Parent**.  `--parent KEY` or `--parent-name NAME` restricts to
   collections under that node.  If both are absent, the parent is the
   library root (all top-level collections).  `--parent-name` matches
   case-insensitively against unique names; ambiguous names error out
   with the list of matches.
2. **Depth**.  `--depth N` controls how far below the parent to walk
   when enumerating *output units*.  `--depth 1` (default) means "one
   `.bib` per top-level collection under the parent, whatever its
   subtree contains".  `--depth 2` means "one `.bib` per top-level
   collection *and* per direct child".  `--depth 0` means "just the
   parent as a single `.bib`" (degenerate; use `export` instead).
3. **Recursion inside each output unit**.
   `--recursive` (default) means each `.bib` includes items from that
   collection *and all its descendants*.  `--no-recursive` means only
   items directly in that collection.

The distinction between `--depth` (how many `.bib` files) and
`--recursive` (how much each `.bib` contains) matters because Zotero
collections don't have owning semantics — an item is "in" every
collection it was added to, and parent/child is purely visual.  Users
almost always want `--recursive` (the grant example is exactly this),
but strict mode is worth having for library curators.

Concrete for the BIDS group example (`--depth 1 --recursive`, default):

```
bibs/
├── bids-and-beps.bib      # items in "BIDS and BEPs" + all descendants
├── related.bib             # items in "Related" + all descendants
├── biosketch-refs.bib      # items in "biosketch-refs" + all descendants
└── index.yaml              # manifest (see below)
```

### Filenames

Zotero collection names are freeform.  Three naming schemes:

| Scheme     | "BIDS and BEPs" | "Related / Adjacent" | "biosketch-refs" |
|------------|-----------------|----------------------|------------------|
| `slug` (default) | `bids-and-beps.bib` | `related-adjacent.bib` | `biosketch-refs.bib` |
| `preserve`       | `BIDS and BEPs.bib` | `Related _ Adjacent.bib` | `biosketch-refs.bib` |
| `key`            | `BZ69VS62.bib`      | `AF7Q2PW1.bib`           | `LM99KT42.bib` |

Slug rules: lowercase, strip diacritics, replace runs of
non-alphanumeric characters with a single hyphen, trim leading/trailing
hyphens.  `preserve` keeps case but replaces path-unsafe characters
(`/`, `\`, control chars) with `_`.

**Collision resolution.** If two collections slug/preserve to the same
filename, append `-<KEY>` to the second file (deterministic by
collection key sort order).  A warning goes to stderr listing the
collision so users know to rename in Zotero.

### Manifest

Every `export-collections` run writes `<output-dir>/index.yaml` (path
overridable via `--manifest`):

```yaml
# Regenerate: docflow zotero export-collections
generated_at: 2026-07-22T14:12:00Z
library:
  id: "5111637"
  mode: group
  name: "BIDS"
parent: null              # or {key, name}
depth: 1
recursive: true
format: bibtex
collections:
  - key: BZ69VS62
    name: "BIDS and BEPs"
    path: ["BIDS and BEPs"]
    file: bids-and-beps.bib
    item_count: 18
    library_version: 4213    # from Zotero's Last-Modified-Version header
  - key: AF7Q2PW1
    name: "Related"
    path: ["Related"]
    file: related.bib
    item_count: 8
    library_version: 4213
```

The manifest is the single source of truth for downstream tooling
(Makefiles, `pandoc` includes, ML pipelines).  It's YAML so users can
hand-diff it in review.  `library_version` lets a future
`--only-changed` optimisation skip regeneration for unchanged
collections.

### Filtering

`--include GLOB` and `--exclude GLOB` operate on the display name
(pre-slug).  Multiple `--include`/`--exclude` are OR'd within each set;
excludes win over includes.  Globs match against the *rightmost* path
component by default; prefix with `**/` to match anywhere in the path.

```
docflow zotero export-collections --include 'BIDS*' --exclude '*archive*'
```

`--skip-empty` (default) omits collections whose recursive item count
is zero.  Manifest still lists them under a `skipped:` array so users
know they weren't forgotten.

### Python API

`ZoteroClient` gains:

```python
def list_collections(
    self,
    parent_key: str | None = None,
    max_depth: int | None = None,
) -> list[CollectionNode]:
    """Return the collection tree rooted at parent_key (None = root)."""

def export_collection_tree(
    self,
    parent_key: str | None = None,
    output_dir: Path,
    *,
    depth: int = 1,
    recursive: bool = True,
    format: str = "bibtex",
    naming: str = "slug",
    include: list[str] | None = None,
    exclude: list[str] | None = None,
    skip_empty: bool = True,
    manifest_path: Path | None = None,
) -> ExportManifest:
    """Write per-collection bibliographies; return the manifest."""
```

`CollectionNode` is a small dataclass: `key`, `name`, `parent_key`,
`children: list[CollectionNode]`, `num_items` (from Zotero's
`meta.numItems`).

`ExportManifest` mirrors the on-disk YAML structure; it is what
`export_collection_tree()` returns even when `manifest_path=None`.

The collection tree is built once via `zot.all_collections(parent_key)`
(pyzotero handles hierarchical fetching) and cached on the manifest.
Per-collection item fetches use the same `_paginated_export` path
already used by `export_bibtex`, extended to accept an optional
`extra_params: dict[str, str]` — when recursive, we OR-union descendant
keys via Zotero's `collectionKey` filter (comma-separated per
[API docs](https://www.zotero.org/support/dev/web_api/v3/basics/search_syntax)):

```
/groups/{id}/items?collectionKey=BZ69VS62,AF7Q2PW1,LM99KT42,...
```

That is one API round-trip per output unit even for a deep subtree.
If a subtree has enough descendants that the URL would exceed the
practical query-string limit (~2 KB), the implementation falls back to
per-collection fetches with client-side de-dup by item key.

### Config

Optional `.docflow/config.yaml` block; every CLI flag has a config
counterpart:

```yaml
zotero:
  bibs:
    output_dir: bibs/
    parent_collection: null       # null = library root
    depth: 1
    recursive: true
    format: bibtex
    naming: slug
    include: []
    exclude: []
    skip_empty: true
    manifest: bibs/index.yaml
```

CLI flags override config; unset flags fall back to config; unset
config falls back to the defaults above.

### Makefile integration

Two new targets in the template, both env-var-guarded like
`refs.bib`:

```makefile
.PHONY: bibs bibs-list

# One .bib per top-level collection (default: bibs/*.bib)
bibs:
	@if [ -z "$$ZOTERO_API_KEY" ]; then \
	  echo "Error: ZOTERO_API_KEY not set"; exit 1; \
	fi
	docflow zotero export-collections

# List available collections without fetching items
bibs-list:
	@if [ -z "$$ZOTERO_API_KEY" ]; then \
	  echo "Error: ZOTERO_API_KEY not set"; exit 1; \
	fi
	docflow zotero list-collections
```

Add `bibs` to the `all:` recipe (opt-in via config?  Or always run
alongside `bib`?).  Recommendation: **not** in `all:` by default — the
API round-trips scale with collection count.  Users who want it wire
it into their local `all:` or run `make bibs` explicitly.

### `docflow zotero list-collections`

Discovery helper (also useful for scripting):

```
docflow zotero list-collections [--parent KEY | --parent-name NAME]
                                [--depth N]
                                [--format text|json|yaml]
                                [--items]                # show item counts
```

Default output is an indented tree with item counts:

```
BIDS and BEPs                                            [BZ69VS62]  (18)
├── BEPs                                                 [BEP12345]  (12)
└── Reserved BEPs                                        [BEP67890]  (3)
Related                                                  [AF7Q2PW1]  (8)
biosketch-refs                                           [LM99KT42]  (5)
```

`--format json` / `--format yaml` are stable-schema outputs for
Makefiles and CI (the JSON form is the same shape as the manifest
minus the run-metadata fields).

## Edge cases

- **Nested collision after slugging.** Two collections at different
  depths that both slug to `foo.bib`.  Handled by the collision rule
  above (append `-<KEY>` to the loser sorted by key).
- **Very large collections.**  Reuse `_paginated_export`'s
  Total-Results loop.  Progress goes to stderr per collection so it
  doesn't pollute captured stdout.
- **Deleted-in-Zotero-since-last-run collections.**  The manifest is
  the previous state; on the next run, files corresponding to
  no-longer-present collection keys go into a `stale:` array in the
  new manifest and are optionally removed with `--prune`.  Default is
  to **leave stale files in place** — safer for anyone who committed
  the `.bib` file.
- **Empty parent.**  If the resolved parent has no descendants, exit
  0 with a warning ("no collections to export") — not an error.
- **Group vs. personal library.**  Same code path; the mode+id come
  from the client init (config or env var).
- **API rate limits.**  Zotero's Read API rate-limits at 240
  req/minute per key; a large tree with many collections could
  approach that.  Add optional `--sleep-between N` (seconds) for
  users on shared keys; default 0.

## Test plan

Unit tests (mocked pyzotero + mocked `urllib.request.urlopen` for the
export path):

- `list_collections()` returns the correct tree given a mocked
  `zot.all_collections()` response with two levels of nesting.
- `list_collections(parent_key="X")` filters correctly.
- `export_collection_tree(depth=1, recursive=True)` writes one file
  per top-level collection, each containing the union of that
  collection's + descendants' items (verify via mocked API call
  URLs).
- `export_collection_tree(depth=1, recursive=False)` writes one file
  per top-level collection with only items directly in that
  collection.
- Slug naming: unicode and diacritic handling
  (`"Réseau BIDS"` → `reseau-bids.bib`).
- Preserve naming: `"a/b"` → `"a_b.bib"`.
- Collision: two collections slug-collide → losing file gains `-KEY`
  suffix; warning is emitted.
- Filters: `--include 'BIDS*'` picks only matching names; excludes
  win.  Path-prefix glob `**/archive*` matches at any depth.
- Empty-collection skipping vs. keeping.
- Manifest is written, has correct schema, and matches the files
  written.
- `--dry-run` prints the plan without writing files or hitting the
  API for items (only lists collections).

CLI tests:

- `docflow zotero export-collections --help` shows all flags.
- `docflow zotero list-collections --format json` output validates
  against the documented schema.
- `docflow zotero export-collections --parent-name "BIDS and BEPs"`
  resolves the parent by name.
- `docflow zotero export-collections --parent-name AMBIGUOUS` errors
  when the name matches multiple collections.
- End-to-end: mocked group with two top-level collections and one
  nested subcollection; verify file layout and manifest.

Makefile:

- `docflow init` emits `bibs` and `bibs-list` targets (`bibs` **not**
  in `all:` by default).

## Non-goals (this design)

- **Committing the `.bib` files to Zotero.**  This is a
  one-way *pull* only.
- **Automatic Zotero → BibTeX round-trip.**  Better BibTeX addon
  remains the authoritative round-trip tool.
- **Per-item filtering inside a collection.**  Filter by collection
  membership, not by item metadata (tags, item type).  Follow-up
  issue if needed.
- **Watchdog / live re-export.**  Users invoke `make bibs`
  explicitly; there is no daemon.
- **Directory nesting matching Zotero hierarchy.**  All output `.bib`
  files land in a flat `output_dir`.  A future flag could turn on
  `output_dir/<parent-slug>/<child-slug>.bib` mirroring, but it
  complicates the manifest and glob patterns.  Ship flat first.

## Rollout

- Additive: no changes to `export_bibtex`, `push_items`, or
  `add-dois`.  Existing spec (`zotero-export-and-routing.md`) is
  unaffected.
- Config schema gains an optional `zotero.bibs` block; unset means
  "defaults".  No breaking changes to existing configs.
- Makefile template additions are guarded by the same
  `ZOTERO_API_KEY` env-var check pattern; they inherit the config-less
  operation semantics documented in the parent spec.

## Open questions

1. **Item-in-multiple-collections dedup.**  If item X is in both
   "BIDS and BEPs" and "Related", it appears in *both* `.bib` files.
   Is that what users want?  In the grant workflow: yes — each
   `.bib` is authoritative for its section and duplication is
   harmless because `pandoc-citeproc` dedups by citation key.  Ship
   as-is; revisit if a user hits real trouble.
2. **`list-collections` vs. `export-collections --dry-run`.**  There's
   overlap: `--dry-run` on export already lists what would be written.
   Keep `list-collections` for the "I just want to see the tree, no
   export flags" case, and make `--dry-run` explicitly say "planned
   export" (not just "the tree").
3. **`--only-changed` optimisation.**  Attractive (Zotero has
   per-library and per-collection version stamps), but adds
   state-file complexity and easy footguns (stale stamp + rebased
   Zotero library).  Not v1; revisit once the base flow is used in
   anger.
