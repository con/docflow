"""Main CLI entry point for docflow."""

import json
import os
import sys
from pathlib import Path
from typing import Any

import click
import yaml

from docflow import __version__
from docflow.config import load_config
from docflow.config.loader import ConfigNotFoundError
from docflow.convert.spreadsheet import (
    convert_spreadsheet,
    extract_citations_from_spreadsheet,
    read_spreadsheet,
)
from docflow.extract.citations import Citation, CitationType
from docflow.extract.docx import extract_comments_from_docx, format_comments_as_json
from docflow.integrations.zotero import (
    SUPPORTED_EXPORT_FORMATS,
    SUPPORTED_NAMING_SCHEMES,
    CollectionNode,
    LibraryResolutionError,
    RouteMatchError,
    RoutingRules,
    ZoteroClient,
    resolve_library_from_key,
)


def _build_zotero_client(
    ctx: click.Context, collection_hint: str | None = None
) -> ZoteroClient:
    """Construct a ZoteroClient from config, or from env vars if no config exists.

    Env-var fallback: ``ZOTERO_API_KEY`` (or ``DOCFLOW_ZOTERO_API_KEY``) is
    the only strictly required variable.  If ``ZOTERO_GROUP_ID`` is not set,
    the group / user library is auto-discovered from the API key via
    Zotero's ``/keys/current`` endpoint; ``collection_hint`` (typically the
    CLI ``--collection``) disambiguates across multiple accessible groups.
    Also respects ``ZOTERO_MODE`` (``group`` | ``personal``, defaults to
    ``group``).  Exits the process with an actionable message on failure.
    """
    try:
        config = load_config(ctx.obj.get("config_path"))
    except ConfigNotFoundError:
        config = None
    except Exception as e:
        click.echo(f"Error loading config: {e}", err=True)
        sys.exit(1)

    if config is not None:
        try:
            return ZoteroClient.from_config(config)
        except ValueError as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(1)

    # No config; try env vars.
    api_key = os.environ.get("ZOTERO_API_KEY") or os.environ.get("DOCFLOW_ZOTERO_API_KEY")
    group_id = (
        os.environ.get("ZOTERO_GROUP_ID")
        or os.environ.get("DOCFLOW_ZOTERO_GROUP_ID")
    )
    mode = os.environ.get("ZOTERO_MODE", "group")

    if not api_key:
        click.echo(
            "Error: no docflow config found, and ZOTERO_API_KEY is not set "
            "in the environment.\n"
            "Either run `docflow init` in this project, or set:\n"
            "  export ZOTERO_API_KEY=...",
            err=True,
        )
        sys.exit(1)

    if not group_id:
        try:
            group_id, mode = resolve_library_from_key(api_key, collection_hint)
        except LibraryResolutionError as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(1)
        except Exception as e:
            click.echo(
                f"Error resolving Zotero library from API key: {e}\n"
                "Set ZOTERO_GROUP_ID explicitly to skip auto-detection.",
                err=True,
            )
            sys.exit(1)

    try:
        return ZoteroClient(group_id=group_id, api_key=api_key, mode=mode)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@click.group()
@click.version_option(version=__version__)
@click.option(
    "--config",
    type=click.Path(exists=True),
    help="Path to config file [default: .docflow/config.yaml]",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging")
@click.pass_context
def main(ctx: click.Context, config: str | None, verbose: bool) -> None:
    """Scholarly document workflow automation with bibliography management.

    docflow helps automate workflows for grants, papers, and other scholarly documents
    by extracting metadata, managing citations, and integrating with tools like Zotero.
    """
    # Ensure that ctx.obj exists and is a dict
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    ctx.obj["verbose"] = verbose


@main.group()
def extract() -> None:
    """Extract metadata from documents."""
    pass


@main.group()
def convert() -> None:
    """Convert between document formats.

    Uses pandoc for high-quality conversions.
    Install pandoc: https://pandoc.org/installing.html
    """
    pass


@convert.command(name="docx-to-md")
@click.argument("input_file", type=click.Path(exists=True))
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output file [default: same name with .md extension]",
)
@click.option(
    "--extract-media",
    type=click.Path(),
    help="Extract images to this directory",
)
@click.option("--standalone", is_flag=True, help="Produce standalone markdown file")
@click.option(
    "--markdown-variant",
    type=click.Choice(["markdown", "gfm", "commonmark", "markdown_strict"]),
    default="markdown",
    help="Pandoc markdown output variant [default: markdown]",
)
def docx_to_md(
    input_file: str,
    output: str | None,
    extract_media: str | None,
    standalone: bool,
    markdown_variant: str,
) -> None:
    """Convert Word document to Markdown.

    Uses pandoc for conversion. Preserves formatting, links, and can extract images.

    \b
    Examples:
        docflow convert docx-to-md manuscript.docx
        docflow convert docx-to-md manuscript.docx -o output.md
        docflow convert docx-to-md manuscript.docx --extract-media ./images
    """
    import re
    import shutil
    import subprocess

    # Check if pandoc is installed
    if not shutil.which("pandoc"):
        click.echo(
            "Error: pandoc is not installed. Install it from https://pandoc.org/installing.html",
            err=True,
        )
        sys.exit(1)

    input_path = Path(input_file)
    output_path = Path(output) if output else input_path.with_suffix(".md")

    # Build pandoc command
    cmd = [
        "pandoc",
        str(input_path),
        "-f",
        "docx",
        "-t",
        markdown_variant,
        "-o",
        str(output_path),
    ]

    if extract_media:
        cmd.extend(["--extract-media", extract_media])

    if standalone:
        cmd.append("--standalone")

    click.echo(f"Converting {input_path} to {output_path}")

    try:
        subprocess.run(cmd, capture_output=True, text=True, check=True)

        # Post-process: remove spurious backslash escapes that pandoc's
        # default markdown writer introduces (escaped quotes, apostrophes,
        # and em-dashes).  These make the .md harder to read/edit and cause
        # problems when round-tripping through Google Docs.
        text = output_path.read_text(encoding="utf-8")
        original = text
        # Unescape apostrophes and quotes that pandoc backslash-escapes
        text = text.replace("\\'", "'")
        text = text.replace('\\"', '"')
        # Unescape em-dash sequences: \-\-\- → --- and \-\-- → ---
        text = re.sub(r"\\-\\-\\-", "---", text)
        text = re.sub(r"\\-\\--", "---", text)
        # Unescape en-dash: \-- → --
        text = text.replace("\\--", "--")
        if text != original:
            output_path.write_text(text, encoding="utf-8")

        click.echo(f"✓ Converted to: {output_path}")

        if extract_media:
            click.echo(f"  Images extracted to: {extract_media}")

    except subprocess.CalledProcessError as e:
        click.echo(f"Error during conversion: {e.stderr}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@convert.command(name="md-to-docx")
@click.argument("input_file", type=click.Path(exists=True))
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output file [default: same name with .docx extension]",
)
@click.option(
    "--reference-doc",
    type=click.Path(exists=True),
    help="Reference .docx for styling",
)
def md_to_docx(input_file: str, output: str | None, reference_doc: str | None) -> None:
    """Convert Markdown to Word document.

    Uses pandoc for conversion. Can use a reference document for styling.

    \b
    Examples:
        docflow convert md-to-docx manuscript.md
        docflow convert md-to-docx manuscript.md -o output.docx
        docflow convert md-to-docx manuscript.md --reference-doc template.docx
    """
    import shutil
    import subprocess

    # Check if pandoc is installed
    if not shutil.which("pandoc"):
        click.echo(
            "Error: pandoc is not installed. Install it from https://pandoc.org/installing.html",
            err=True,
        )
        sys.exit(1)

    input_path = Path(input_file)
    output_path = Path(output) if output else input_path.with_suffix(".docx")

    # Build pandoc command
    cmd = ["pandoc", str(input_path), "-f", "markdown", "-t", "docx", "-o", str(output_path)]

    if reference_doc:
        cmd.extend(["--reference-doc", reference_doc])

    click.echo(f"Converting {input_path} to {output_path}")

    try:
        subprocess.run(cmd, capture_output=True, text=True, check=True)

        click.echo(f"✓ Converted to: {output_path}")

        if reference_doc:
            click.echo(f"  Using reference doc: {reference_doc}")

    except subprocess.CalledProcessError as e:
        click.echo(f"Error during conversion: {e.stderr}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@convert.command(name="xlsx-to-tsv")
@click.argument("input_file", type=click.Path(exists=True))
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output file [default: converted/<name>.tsv]",
)
@click.option(
    "--citation-columns",
    multiple=True,
    help="Columns to scan for citations (can specify multiple times)",
)
@click.option("--no-citations", is_flag=True, help="Skip citation extraction")
@click.option("--format", "-f", type=click.Choice(["tsv", "csv"]), default="tsv")
@click.pass_context
def xlsx_to_tsv(
    ctx: click.Context,
    input_file: str,
    output: str | None,
    citation_columns: tuple[str, ...],
    no_citations: bool,
    format: str,
) -> None:
    """Convert Excel/Sheets to TSV/CSV with citation extraction.

    Converts spreadsheets to TSV (or CSV) format for version control and analysis.
    Automatically extracts citations from specified columns (DOI, arXiv, PMID, URLs).

    \b
    Examples:
        docflow convert xlsx-to-tsv data.xlsx
        docflow convert xlsx-to-tsv data.xlsx --citation-columns publication_url
        docflow convert xlsx-to-tsv data.xlsx -o output.tsv --format csv
    """
    input_path = Path(input_file)

    # Determine output path
    if output:
        output_path = Path(output)
    else:
        # Default: converted/<name>.tsv
        converted_dir = Path("converted")
        converted_dir.mkdir(exist_ok=True)
        output_path = converted_dir / input_path.with_suffix(f".{format}").name

    click.echo(f"Converting {input_path} to {output_path}")

    try:
        # Convert spreadsheet
        citation_cols = list(citation_columns) if citation_columns else None
        spreadsheet = convert_spreadsheet(
            input_path,
            output_path,
            output_format=format,
            extract_citations_flag=not no_citations,
            citation_columns=citation_cols,
        )

        click.echo(f"✓ Converted {len(spreadsheet.data)} rows to: {output_path}")

        if not no_citations and spreadsheet.citations:
            click.echo(f"  Extracted {len(spreadsheet.citations)} citation(s)")

            # Save citations to JSON
            citations_path = output_path.with_name(
                f"{output_path.stem}_citations.json"
            )
            citations_data = {
                "source_file": str(input_path),
                "citations": [c.to_dict() for c in spreadsheet.citations],
            }
            with open(citations_path, "w", encoding="utf-8") as f:
                json.dump(citations_data, f, indent=2, ensure_ascii=False)

            click.echo(f"  Saved citations to: {citations_path}")

    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error converting spreadsheet: {e}", err=True)
        sys.exit(1)


@extract.command(name="spreadsheet-citations")
@click.argument("files", nargs=-1, type=click.Path(exists=True), required=True)
@click.option(
    "--columns",
    multiple=True,
    help="Columns to scan for citations (can specify multiple times)",
)
def spreadsheet_citations(files: tuple[str, ...], columns: tuple[str, ...]) -> None:
    """Extract citations from spreadsheet columns.

    Scans specified columns (or default columns) for DOIs, URLs, PMIDs, arXiv IDs.
    Saves citations to <filename>_citations.json.

    Default columns: publication_url, doi, url, pmid, reference

    \b
    Examples:
        docflow extract spreadsheet-citations data.xlsx
        docflow extract spreadsheet-citations data.xlsx --columns publication_url
        docflow extract spreadsheet-citations *.xlsx --columns doi --columns url
    """
    citation_cols = list(columns) if columns else None

    for file_path in files:
        path = Path(file_path)

        click.echo(f"Processing: {path}")

        try:
            # Read spreadsheet
            spreadsheet = read_spreadsheet(path)

            # Extract citations
            citations = extract_citations_from_spreadsheet(spreadsheet, citation_cols)

            if not citations:
                click.echo("  No citations found")
                continue

            click.echo(f"  Found {len(citations)} citation(s)")

            # Save to JSON
            output_path = path.with_name(f"{path.stem}_citations.json")
            citations_data = {
                "source_file": str(path),
                "citations": [c.to_dict() for c in citations],
            }

            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(citations_data, f, indent=2, ensure_ascii=False)

            click.echo(f"  Saved to: {output_path}")

        except Exception as e:
            click.echo(f"Error processing {path}: {e}", err=True)
            sys.exit(1)


@main.group()
def sync() -> None:
    """Sync with external platforms."""
    pass


@main.group()
def zotero() -> None:
    """Manage Zotero bibliography."""
    pass


@main.group()
def config_cmd() -> None:
    """Validate and manage configuration."""
    pass


# Rename to avoid conflict with config parameter
main.add_command(config_cmd, name="config")


@extract.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True), required=True)
@click.option(
    "--source",
    type=click.Choice(["docx", "gdocs"]),
    help="Source type [default: auto-detect]",
)
@click.option("--threading/--no-threading", default=True, help="Parse comment threading")
@click.option("--alert", help="Regex pattern for highlighted comments")
@click.option(
    "--output",
    type=click.Choice(["json", "md", "csv"]),
    default="json",
    help="Output format",
)
@click.option("--quiet", "-q", is_flag=True, help="Suppress terminal output")
def comments(
    files: tuple[str, ...],
    source: str | None,
    threading: bool,
    alert: str | None,
    output: str,
    quiet: bool,
) -> None:
    """Extract comments from Word documents or Google Docs.

    \b
    Examples:
        docflow extract comments manuscript.docx
        docflow extract comments gdrive/*.docx
        docflow extract comments --no-threading file.docx
        docflow extract comments --output json file.docx
    """
    if source == "gdocs":
        click.echo("Google Docs extraction not yet implemented", err=True)
        sys.exit(1)

    # Process each file
    for file_path in files:
        path = Path(file_path)

        if not quiet:
            click.echo(f"Processing: {path}")

        try:
            # Extract comments
            comments_list = extract_comments_from_docx(
                path, threading=threading, extract_citations_flag=True
            )

            # Generate output filename
            output_path = path.with_name(f"{path.stem}_comments.{output}")

            # Format and save
            if output == "json":
                data = format_comments_as_json(comments_list)
                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)

                if not quiet:
                    click.echo(f"  Found {len(comments_list)} comment(s)")
                    citation_count = sum(
                        len(c.citations) for c in comments_list
                    )
                    if citation_count > 0:
                        click.echo(f"  Extracted {citation_count} citation(s)")
                    click.echo(f"  Saved to: {output_path}")
            else:
                click.echo(f"Output format '{output}' not yet implemented", err=True)
                sys.exit(1)

        except FileNotFoundError:
            click.echo(f"Error: File not found: {path}", err=True)
            sys.exit(1)
        except ValueError as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(1)
        except Exception as e:
            click.echo(f"Error processing {path}: {e}", err=True)
            sys.exit(1)


def _load_citations(files: tuple[str, ...]) -> list[Citation]:
    """Load Citation objects from citation-JSON files.

    Recognises the optional per-item ``collection`` and ``tags`` fields
    introduced for per-collection routing.
    """
    citations: list[Citation] = []
    for file_path in files:
        path = Path(file_path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        for cit_data in data.get("citations", []):
            citations.append(
                Citation(
                    type=CitationType(cit_data["type"]),
                    value=cit_data["value"],
                    context=cit_data.get("context", ""),
                    collection=cit_data.get("collection"),
                    tags=list(cit_data.get("tags") or []),
                )
            )
    return citations


@zotero.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True), required=True)
@click.option("--collection", help="Zotero collection key")
@click.pass_context
def check(
    ctx: click.Context, files: tuple[str, ...], collection: str | None
) -> None:
    """Check which citations would be added to Zotero (dry-run).

    Loads citations from JSON files (created by 'docflow extract comments')
    and checks which ones are new vs. already in your Zotero library.

    \b
    Examples:
        docflow zotero check manuscript_comments.json
        docflow zotero check --collection ABCD1234 *.json
    """
    client = _build_zotero_client(ctx, collection_hint=collection)

    # Load citations from all files
    try:
        all_citations = _load_citations(files)
    except Exception as e:
        click.echo(f"Error loading citations: {e}", err=True)
        sys.exit(1)

    if not all_citations:
        click.echo("No citations found in input files")
        return

    click.echo(f"Loaded {len(all_citations)} citation(s)")
    click.echo("Checking against Zotero library...")

    # Check items
    result = client.check_items(all_citations, collection_key=collection)

    # Display results
    click.echo(f"\n✓ New: {len(result['new'])}")
    click.echo(f"  Already in library: {len(result['existing'])}")
    click.echo(f"  Failed: {len(result['failed'])}")

    if result["new"]:
        click.echo("\nNew citations that would be added:")
        for cit in result["new"]:
            click.echo(f"  • {cit.type.value}: {cit.value}")

    if result["existing"]:
        click.echo("\nAlready in library (will be skipped):")
        for cit in result["existing"]:
            click.echo(f"  • {cit.type.value}: {cit.value}")


@zotero.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True), required=True)
@click.option("--collection", help="Zotero collection key (default destination)")
@click.option(
    "--rules",
    type=click.Path(exists=True, dir_okay=False),
    help="YAML routing rules for per-citation collection assignment",
)
@click.option("--dry-run", is_flag=True, help="Preview without actually pushing")
@click.pass_context
def push(
    ctx: click.Context,
    files: tuple[str, ...],
    collection: str | None,
    rules: str | None,
    dry_run: bool,
) -> None:
    """Push citations to Zotero library.

    Loads citations from JSON files and adds them to your Zotero library.
    Automatically fetches metadata from CrossRef for DOIs and deduplicates.

    Citations in the input JSON may carry an optional ``collection`` field
    that overrides ``--collection`` for that entry.  For richer routing,
    supply ``--rules RULES.yaml``.

    \b
    Examples:
        docflow zotero push manuscript_comments.json
        docflow zotero push --dry-run *.json
        docflow zotero push --collection ABCD1234 file.json
        docflow zotero push --rules routes.yaml file.json
    """
    client = _build_zotero_client(ctx, collection_hint=collection)

    # Load citations
    try:
        all_citations = _load_citations(files)
    except Exception as e:
        click.echo(f"Error loading citations: {e}", err=True)
        sys.exit(1)

    # Load routing rules if requested
    routing: RoutingRules | None = None
    if rules:
        try:
            routing = RoutingRules.from_file(Path(rules))
        except (RouteMatchError, OSError) as e:
            click.echo(f"Error loading rules: {e}", err=True)
            sys.exit(1)

    if not all_citations:
        click.echo("No citations found in input files")
        return

    click.echo(f"Loaded {len(all_citations)} citation(s)")

    if dry_run:
        click.echo("DRY RUN - No changes will be made")

    # Push items
    result = client.push_items(
        all_citations, collection_key=collection, dry_run=dry_run, rules=routing
    )

    # Display results
    if dry_run:
        click.echo(f"\n✓ Would add: {len(result['new'])}")
        click.echo(f"  Would skip (existing): {len(result['existing'])}")
    else:
        click.echo(f"\n✓ Added: {len(result['added'])}")
        click.echo(f"  Skipped (existing): {len(result['skipped'])}")
        click.echo(f"  Failed: {len(result['failed'])}")

        if result["added"]:
            click.echo("\nSuccessfully added:")
            for cit in result["added"]:
                click.echo(f"  • {cit.type.value}: {cit.value}")

        if result["failed"]:
            click.echo("\nFailed to add:")
            for cit in result["failed"]:
                click.echo(f"  • {cit.type.value}: {cit.value}")
            sys.exit(1)


@zotero.command()
@click.option(
    "--collection",
    default=None,
    help="Zotero collection key; omit to export the whole library. "
    "Pass an empty string to override a configured default.",
)
@click.option(
    "--format",
    "-f",
    "format_",
    type=click.Choice(list(SUPPORTED_EXPORT_FORMATS)),
    default="bibtex",
    show_default=True,
    help="Export format",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default=None,
    help="Output file path [default: stdout]",
)
@click.pass_context
def export(
    ctx: click.Context,
    collection: str | None,
    format_: str,
    output: str | None,
) -> None:
    """Export Zotero library (or a collection) to BibTeX/CSL-JSON/RIS.

    \b
    Examples:
        docflow zotero export > refs.bib
        docflow zotero export --output refs.bib
        docflow zotero export --collection ABCD1234 --format csljson
        docflow zotero export --format ris -o refs.ris
    """
    client = _build_zotero_client(ctx, collection_hint=collection or None)

    # Resolve collection: CLI wins.  ``--collection ""`` explicitly means
    # "no collection" (whole library).  When neither the CLI flag nor a
    # config default is present, whole-library export is the default.
    config_default: str | None = None
    try:
        cfg = load_config(ctx.obj.get("config_path"))
        if cfg.zotero:
            config_default = cfg.zotero.collection_key
    except ConfigNotFoundError:
        pass
    except Exception:
        # Non-fatal – client already built from env vars if we got here.
        pass

    if collection is None:
        coll_key: str | None = config_default
    elif collection == "":
        coll_key = None
    else:
        coll_key = collection

    try:
        content = client.export_bibtex(
            collection_key=coll_key,
            output_path=Path(output) if output else None,
            format=format_,
        )
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    if output:
        click.echo(f"Wrote {len(content)} bytes to {output}", err=True)
    else:
        click.echo(content, nl=False)


@zotero.command(name="add-dois")
@click.argument("file", type=click.Path(exists=True, dir_okay=False), required=False)
@click.option("--collection", help="Zotero collection key")
@click.option("--dry-run", is_flag=True, help="Preview without actually pushing")
@click.pass_context
def add_dois(
    ctx: click.Context,
    file: str | None,
    collection: str | None,
    dry_run: bool,
) -> None:
    """Push a plain-text list of DOIs to Zotero.

    One DOI per line; blank lines and lines starting with '#' are ignored.
    Reads from FILE if given, otherwise from stdin.

    \b
    Examples:
        docflow zotero add-dois --collection ABCD1234 < dois.txt
        docflow zotero add-dois dois.txt
    """
    client = _build_zotero_client(ctx, collection_hint=collection)

    if file:
        text = Path(file).read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()

    dois: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        dois.append(line)

    if not dois:
        click.echo("No DOIs found on input", err=True)
        return

    citations = [
        Citation(
            type=(
                CitationType.BIORXIV
                if doi.startswith("10.1101/")
                else CitationType.DOI
            ),
            value=doi,
        )
        for doi in dois
    ]

    click.echo(f"Loaded {len(citations)} DOI(s)")
    if dry_run:
        click.echo("DRY RUN - No changes will be made")

    result = client.push_items(
        citations, collection_key=collection, dry_run=dry_run
    )

    if dry_run:
        click.echo(f"\n✓ Would add: {len(result['new'])}")
        click.echo(f"  Would skip (existing): {len(result['existing'])}")
    else:
        click.echo(f"\n✓ Added: {len(result['added'])}")
        click.echo(f"  Skipped (existing): {len(result['skipped'])}")
        click.echo(f"  Failed: {len(result['failed'])}")

        if result["failed"]:
            click.echo("\nFailed to add:")
            for cit in result["failed"]:
                click.echo(f"  • {cit.type.value}: {cit.value}")
            sys.exit(1)


def _print_collection_tree(nodes: list[CollectionNode], indent: int = 0) -> None:
    """Render a CollectionNode tree as an indented text listing."""
    for node in nodes:
        prefix = "  " * indent
        click.echo(
            f"{prefix}{node.name:<50} [{node.key}]  ({node.num_items})"
        )
        if node.children:
            _print_collection_tree(node.children, indent + 1)


def _nodes_to_json(nodes: list[CollectionNode]) -> list[dict[str, Any]]:
    """Serialise a CollectionNode tree as a JSON-safe list of dicts."""
    return [
        {
            "key": n.key,
            "name": n.name,
            "parent_key": n.parent_key,
            "num_items": n.num_items,
            "children": _nodes_to_json(n.children),
        }
        for n in nodes
    ]


@zotero.command(name="list-collections")
@click.option("--parent", default=None, help="Collection key to root the tree")
@click.option(
    "--format",
    "-f",
    "format_",
    type=click.Choice(["text", "json", "yaml"]),
    default="text",
    show_default=True,
    help="Output format",
)
@click.pass_context
def list_collections(
    ctx: click.Context, parent: str | None, format_: str
) -> None:
    """List Zotero collections as a tree (name, key, item count).

    \b
    Examples:
        docflow zotero list-collections
        docflow zotero list-collections --parent BZ69VS62
        docflow zotero list-collections --format json
    """
    client = _build_zotero_client(ctx, collection_hint=parent)
    nodes = client.list_collections(parent_key=parent)

    if format_ == "text":
        if not nodes:
            click.echo("(no collections)")
            return
        _print_collection_tree(nodes)
    elif format_ == "json":
        click.echo(json.dumps(_nodes_to_json(nodes), indent=2))
    else:  # yaml
        click.echo(yaml.safe_dump(_nodes_to_json(nodes), sort_keys=False), nl=False)


@zotero.command(name="export-collections")
@click.option("--parent", default=None, help="Collection key to root under")
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(),
    default="bibs",
    show_default=True,
    help="Directory to write per-collection files into",
)
@click.option(
    "--format",
    "-f",
    "format_",
    type=click.Choice(list(SUPPORTED_EXPORT_FORMATS)),
    default="bibtex",
    show_default=True,
    help="Export format",
)
@click.option(
    "--naming",
    type=click.Choice(list(SUPPORTED_NAMING_SCHEMES)),
    default="slug",
    show_default=True,
    help="Filename derivation from collection name",
)
@click.option(
    "--recursive/--no-recursive",
    default=True,
    show_default=True,
    help="Include items from subcollections in each output .bib",
)
@click.option(
    "--skip-empty/--keep-empty",
    default=True,
    show_default=True,
    help="Omit collections with zero items after fetching",
)
@click.option(
    "--manifest",
    type=click.Path(),
    default=None,
    help="Manifest path [default: <output-dir>/index.yaml]",
)
@click.pass_context
def export_collections(
    ctx: click.Context,
    parent: str | None,
    output_dir: str,
    format_: str,
    naming: str,
    recursive: bool,
    skip_empty: bool,
    manifest: str | None,
) -> None:
    """Export each top-level collection to its own bibliography file.

    Writes one file per (top-level) collection under the given parent,
    plus a YAML manifest mapping keys → names → filenames.

    \b
    Examples:
        docflow zotero export-collections
        docflow zotero export-collections --parent BZ69VS62 -o bibs/
        docflow zotero export-collections --naming preserve --format csljson
    """
    client = _build_zotero_client(ctx, collection_hint=parent)
    out = Path(output_dir)
    manifest_path = Path(manifest) if manifest else None

    manifest_dict = client.export_collection_tree(
        output_dir=out,
        parent_key=parent,
        format=format_,
        naming=naming,
        recursive=recursive,
        skip_empty=skip_empty,
        manifest_path=manifest_path,
    )

    written = manifest_dict.get("collections") or []
    skipped = manifest_dict.get("skipped") or []
    click.echo(f"✓ Wrote {len(written)} file(s) to {out}/")
    for entry in written:
        click.echo(f"  • {entry['file']} ({entry['item_count']} items)")
    if skipped:
        click.echo(f"  Skipped {len(skipped)} empty collection(s):")
        for entry in skipped:
            click.echo(f"    - {entry['name']} [{entry['key']}]")


@main.command()
@click.option("--name", help="Project name", required=True)
@click.option(
    "--gdrive-remote",
    help="Google Drive rclone remote (e.g., 'gdrive:MyFolder/')",
)
@click.option("--gdrive-local", default="gdrive/", help="Local sync directory")
@click.option("--zotero-group-id", help="Zotero group ID")
@click.option("--no-makefile", is_flag=True, help="Don't create Makefile")
@click.argument("path", required=False, default=".")
def init(
    name: str,
    gdrive_remote: str | None,
    gdrive_local: str,
    zotero_group_id: str | None,
    no_makefile: bool,
    path: str,
) -> None:
    """Initialize docflow project with config and Makefile.

    Creates .docflow/config.yaml and Makefile for automated workflow.
    If the target directory is not already a git repo, runs:

    \b
        datalad create -c text2git <path>

    \b
    Examples:
        docflow init --name "My Paper"
        docflow init --name "DANDI Paper" --gdrive-remote "gdrive:DANDI/"
        docflow init --name "Grant" --zotero-group-id "12345"

    \b
    This creates:
        .docflow/config.yaml  - Project configuration
        Makefile              - Automated workflow (sync, convert, extract)
        .gitignore            - Ignore generated/cache files

    \b
    Then run:
        make          # Sync, convert to markdown, extract comments
        make all      # Full workflow including Zotero check
    """
    import subprocess

    project_path = Path(path)
    docflow_dir = project_path / ".docflow"
    config_file = docflow_dir / "config.yaml"
    makefile = project_path / "Makefile"

    # Run datalad create if not already a git repo
    if not (project_path / ".git").exists():
        try:
            subprocess.run(
                ["datalad", "create", "-c", "text2git", str(project_path)],
                check=True,
            )
            click.echo(f"Initialized datalad dataset: {project_path}")
        except FileNotFoundError:
            click.echo(
                "Warning: datalad not found - skipping dataset creation. "
                "Install with: pip install datalad",
                err=True,
            )
        except subprocess.CalledProcessError as e:
            click.echo(f"Warning: datalad create failed: {e}", err=True)

    # Create .docflow directory
    docflow_dir.mkdir(parents=True, exist_ok=True)
    click.echo(f"Created directory: {docflow_dir}")

    # Create .gitignore
    gitignore = project_path / ".gitignore"
    if not gitignore.exists():
        gitignore_content = """\
# Snakemake working directory
.snakemake/

# Snakemake sync markers
*.done

# docflow cache
.docflow/cache/

# Files synced from Google Drive (large binaries)
gdrive/

# Generated files (reproducible from sources)
converted/

# Python
__pycache__/
*.py[cod]
*.egg-info/
.venv/
venvs/

# OS junk
.DS_Store
Thumbs.db
desktop.ini

# Editor junk
*~
*.swp
*.swo
.idea/
.vscode/

# Temporary files
*.tmp
*.bak
*.orig
"""
        gitignore.write_text(gitignore_content)
        click.echo(f"Created .gitignore: {gitignore}")

    # Generate config.yaml
    config_content = f"""project:
  name: "{name}"
  type: "generic"
  description: ""
"""

    if gdrive_remote:
        config_content += f"""
sync:
  google_drive:
    enabled: true
    remote: "{gdrive_remote}"
    local_path: "{gdrive_local}"
    patterns:
      - "*.docx"
      - "!~$*.docx"  # Exclude temp files
"""

    if zotero_group_id:
        config_content += f"""
zotero:
  mode: "group"
  group_id: "{zotero_group_id}"
  api_key_env: "ZOTERO_API_KEY"
"""

    config_content += """
extract:
  comments:
    threading: true
    output_format: "json"

output:
  logs:
    level: "INFO"
    file: ".docflow/cache/docflow.log"
"""

    with open(config_file, "w") as f:
        f.write(config_content)
    click.echo(f"Created config: {config_file}")

    # Generate Makefile
    if not no_makefile:
        # Read template
        template_path = Path(__file__).parent.parent / "templates" / "Makefile.template"
        if not template_path.exists():
            click.echo(
                f"Warning: Makefile template not found at {template_path}", err=True
            )
        else:
            with open(template_path) as f:
                makefile_content = f.read()

            # Substitute variables
            makefile_content = makefile_content.replace(
                "{project_name}", name
            ).replace(
                "{gdrive_remote}", gdrive_remote or "gdrive:MyFolder/"
            ).replace(
                "{gdrive_local}", gdrive_local
            )

            with open(makefile, "w") as f:
                f.write(makefile_content)
            click.echo(f"Created Makefile: {makefile}")

    # Show next steps
    click.echo("\n✓ Project initialized successfully!")
    click.echo("\nNext steps:")
    click.echo("1. Edit .docflow/config.yaml with your settings")
    if gdrive_remote:
        click.echo("2. Sync documents: make sync")
        click.echo("3. Run workflow: make")
    else:
        click.echo("2. Configure Google Drive remote in .docflow/config.yaml")
    if zotero_group_id:
        click.echo("4. Set ZOTERO_API_KEY: export ZOTERO_API_KEY='your-key'")
        click.echo("5. Check citations: make zotero-check")
    click.echo("\nRun 'make help' to see all available targets.")


if __name__ == "__main__":
    main()
