"""Main CLI entry point for docflow."""

import click

from docflow import __version__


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
    """Convert between document formats."""
    pass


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

    Examples:
        docflow extract comments gdrive/*.docx
        docflow extract comments --source gdocs 1a2b3c4d5e6f
        docflow extract comments --alert "@dartmouth" file.docx
    """
    click.echo("Extract comments functionality - coming soon!")
    click.echo(f"Files: {files}")
    click.echo(f"Source: {source or 'auto-detect'}")
    click.echo(f"Threading: {threading}")
    if alert:
        click.echo(f"Alert pattern: {alert}")
    click.echo(f"Output format: {output}")


@zotero.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True))
@click.option("--collection", help="Zotero collection key")
@click.option("--verbose", "-v", is_flag=True, help="Show detailed metadata")
def check(files: tuple[str, ...], collection: str | None, verbose: bool) -> None:
    """Preview what would be added to Zotero (dry-run).

    Example:
        docflow zotero check gdrive/*_comments.json
    """
    click.echo("Zotero check functionality - coming soon!")
    if files:
        click.echo(f"Files: {files}")
    if collection:
        click.echo(f"Collection: {collection}")


@main.command()
@click.option(
    "--template",
    type=click.Choice(["grant-nih-r01", "paper-nature", "blog-technical"]),
    help="Template type",
)
@click.option("--name", help="Project name")
@click.option("--interactive", "-i", is_flag=True, help="Interactive setup wizard")
@click.argument("path", required=False, default=".")
def init(template: str | None, name: str | None, interactive: bool, path: str) -> None:
    """Initialize new project from template.

    Example:
        docflow init --template grant-nih-r01 --name "My Grant"

    This will create:
        .docflow/config.yaml
        .docflow/prompts/grant-nih-r01.md
        Makefile
        README.md
    """
    click.echo("Init functionality - coming soon!")
    if template:
        click.echo(f"Template: {template}")
    if name:
        click.echo(f"Project name: {name}")
    click.echo(f"Path: {path}")


if __name__ == "__main__":
    main()
