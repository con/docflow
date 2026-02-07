"""Configuration schema using Pydantic for validation."""

from typing import Any

from pydantic import BaseModel, Field, field_validator


class ProjectConfig(BaseModel):
    """Project metadata configuration."""

    name: str = Field(..., description="Project name")
    type: str = Field(
        default="generic",
        description="Document type: grant-nih-r01, paper-nature, blog-technical, etc.",
    )
    description: str = Field(default="", description="Project description")


class GoogleDriveConfig(BaseModel):
    """Google Drive sync configuration."""

    enabled: bool = Field(default=True, description="Enable Google Drive sync")
    remote: str = Field(..., description="rclone remote path (e.g., 'gdrive:My Folder/')")
    local_path: str = Field(default="gdrive/", description="Local directory path")
    patterns: list[str] = Field(
        default_factory=lambda: ["*.docx", "!~$*.docx"],
        description="File patterns to sync",
    )


class OverleafConfig(BaseModel):
    """Overleaf integration configuration."""

    enabled: bool = Field(default=False, description="Enable Overleaf integration")
    project_id: str | None = Field(None, description="Overleaf project ID")
    submodule_path: str = Field(
        default="overleaf/", description="Git submodule path for Overleaf"
    )
    auto_sync: bool = Field(
        default=False,
        description="Auto-sync to Overleaf (manual sync recommended to avoid conflicts)",
    )


class SyncConfig(BaseModel):
    """Sync configuration for external platforms."""

    google_drive: GoogleDriveConfig | None = None
    overleaf: OverleafConfig | None = None


class ZoteroExportConfig(BaseModel):
    """Zotero export configuration."""

    format: str = Field(default="bibtex", description="Export format (bibtex, etc.)")
    output_path: str = Field(
        default="references.bib", description="Output file path for bibliography"
    )
    auto_update: bool = Field(
        default=True, description="Auto-update bibliography after each push"
    )


class ZoteroIntegrationConfig(BaseModel):
    """Zotero integration settings."""

    google_docs_connector: str = Field(
        default="warn",
        description="Handling for Google Docs connector: 'warn', 'ignore', 'error'",
    )
    prefer_comment_extraction: bool = Field(
        default=True,
        description="Prefer extracting citations from comments over direct connector",
    )


class ZoteroConfig(BaseModel):
    """Zotero bibliography management configuration."""

    mode: str = Field(default="group", description="Zotero mode: 'group' or 'personal'")
    group_id: str | None = Field(None, description="Zotero group ID")
    collection_key: str | None = Field(None, description="Zotero collection key")
    api_key_env: str = Field(
        default="ZOTERO_API_KEY",
        description="Environment variable name for Zotero API key",
    )
    export: ZoteroExportConfig = Field(
        default_factory=lambda: ZoteroExportConfig(), description="Export settings"
    )
    integration: ZoteroIntegrationConfig = Field(
        default_factory=lambda: ZoteroIntegrationConfig(), description="Integration settings"
    )

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        """Validate Zotero mode."""
        if v not in ["group", "personal"]:
            raise ValueError("mode must be 'group' or 'personal'")
        return v


class CitationPattern(BaseModel):
    """Custom citation pattern configuration."""

    pattern: str = Field(..., description="Regular expression pattern")
    type: str = Field(..., description="Citation type identifier")


class CitationsConfig(BaseModel):
    """Citation detection configuration."""

    patterns: dict[str, Any] = Field(
        default_factory=lambda: {
            "enabled": ["doi", "arxiv", "pmid", "url"],
            "custom": [],
        },
        description="Citation pattern configuration",
    )


class CommentsConfig(BaseModel):
    """Comment extraction configuration."""

    sources: list[str] = Field(
        default_factory=list, description="Source file patterns for comment extraction"
    )
    threading: bool = Field(
        default=True, description="Parse comment threading/nesting"
    )
    alert_regex: str | None = Field(
        default=None, description="Regex pattern to highlight specific comments"
    )
    output_format: str = Field(
        default="json", description="Output format: json, md, csv"
    )
    output_suffix: str = Field(
        default="_comments.json", description="Suffix for output files"
    )

    @field_validator("output_format")
    @classmethod
    def validate_output_format(cls, v: str) -> str:
        """Validate output format."""
        if v not in ["json", "md", "csv"]:
            raise ValueError("output_format must be 'json', 'md', or 'csv'")
        return v


class GoogleDocsConfig(BaseModel):
    """Google Docs API configuration."""

    credentials_path: str = Field(
        default=".docflow/cache/gdocs_credentials.json",
        description="Path to OAuth credentials file",
    )
    scopes: list[str] = Field(
        default_factory=lambda: [
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/drive.comments.readonly",
        ],
        description="OAuth scopes for Google Drive API",
    )


class ExtractConfig(BaseModel):
    """Metadata extraction configuration."""

    comments: CommentsConfig = Field(
        default_factory=lambda: CommentsConfig(), description="Comment extraction settings"
    )
    google_docs: GoogleDocsConfig = Field(
        default_factory=lambda: GoogleDocsConfig(), description="Google Docs API settings"
    )


class COSTARConfig(BaseModel):
    """COSTAR framework configuration for AI prompts."""

    framework: str = Field(
        default="COSTAR",
        description="AI context framework: COSTAR (Context, Objective, Style, Tone, Audience, Response)",
    )
    max_tokens: int = Field(
        default=8000, description="Maximum tokens for AI context window"
    )


class AIConfig(BaseModel):
    """AI assistance configuration."""

    prompts_dir: str = Field(
        default=".docflow/prompts/", description="Directory for AI prompt templates"
    )
    active_prompt: str | None = Field(
        default=None, description="Active prompt template (e.g., 'grant-nih-r01.md')"
    )
    context_engineering: COSTARConfig = Field(
        default_factory=lambda: COSTARConfig(), description="Context engineering settings"
    )


class WordCountConfig(BaseModel):
    """Word count configuration."""

    method: str = Field(default="pandoc", description="Counting method: pandoc, wc, texcount")
    limits: dict[str, int] = Field(
        default_factory=dict, description="Section word limits (e.g., {'abstract': 150})"
    )

    @field_validator("method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        """Validate word count method."""
        if v not in ["pandoc", "wc", "texcount"]:
            raise ValueError("method must be 'pandoc', 'wc', or 'texcount'")
        return v


class FiguresConfig(BaseModel):
    """Figure extraction configuration."""

    extract: bool = Field(default=True, description="Extract figures from documents")
    output_dir: str = Field(default="figures/", description="Output directory for figures")
    formats: list[str] = Field(
        default_factory=lambda: ["png", "jpg", "pdf"],
        description="Supported figure formats",
    )


class MetadataConfig(BaseModel):
    """Document metadata configuration."""

    wordcount: WordCountConfig = Field(
        default_factory=lambda: WordCountConfig(), description="Word count settings"
    )
    figures: FiguresConfig = Field(
        default_factory=lambda: FiguresConfig(), description="Figure extraction settings"
    )


class LogsConfig(BaseModel):
    """Logging configuration."""

    level: str = Field(default="INFO", description="Log level: DEBUG, INFO, WARNING, ERROR")
    file: str = Field(
        default=".docflow/cache/docflow.log", description="Log file path"
    )
    console: bool = Field(default=True, description="Enable console logging")

    @field_validator("level")
    @classmethod
    def validate_level(cls, v: str) -> str:
        """Validate log level."""
        if v not in ["DEBUG", "INFO", "WARNING", "ERROR"]:
            raise ValueError("level must be DEBUG, INFO, WARNING, or ERROR")
        return v.upper()


class SpreadsheetConfig(BaseModel):
    """Spreadsheet conversion configuration."""

    output_format: str = Field(
        default="tsv", description="Output format: tsv, csv, json"
    )
    citation_columns: list[str] = Field(
        default_factory=lambda: ["publication_url", "doi", "url", "pmid", "reference"],
        description="Columns to scan for citations",
    )

    @field_validator("output_format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        """Validate output format."""
        if v not in ["tsv", "csv", "json"]:
            raise ValueError("output_format must be 'tsv', 'csv', or 'json'")
        return v


class ConvertConfig(BaseModel):
    """Conversion settings."""

    output_dir: str = Field(
        default="converted/", description="Directory for converted files"
    )
    spreadsheets: SpreadsheetConfig = Field(
        default_factory=lambda: SpreadsheetConfig(),
        description="Spreadsheet conversion settings",
    )


class OutputConfig(BaseModel):
    """Output configuration."""

    logs: LogsConfig = Field(default_factory=lambda: LogsConfig(), description="Logging settings")


class DocflowConfig(BaseModel):
    """Root configuration schema for docflow."""

    project: ProjectConfig
    sync: SyncConfig | None = Field(
        default_factory=lambda: SyncConfig(), description="Sync configuration"
    )
    zotero: ZoteroConfig | None = None
    citations: CitationsConfig = Field(
        default_factory=lambda: CitationsConfig(), description="Citation detection settings"
    )
    extract: ExtractConfig = Field(
        default_factory=lambda: ExtractConfig(), description="Metadata extraction settings"
    )
    ai: AIConfig = Field(default_factory=lambda: AIConfig(), description="AI assistance settings")
    metadata: MetadataConfig = Field(
        default_factory=lambda: MetadataConfig(), description="Document metadata settings"
    )
    convert: ConvertConfig = Field(
        default_factory=lambda: ConvertConfig(), description="Conversion settings"
    )
    output: OutputConfig = Field(
        default_factory=lambda: OutputConfig(), description="Output settings"
    )

    model_config = {"extra": "allow"}  # Allow extra fields for extensibility


# Document-type-specific defaults
DOCUMENT_TYPE_DEFAULTS: dict[str, dict[str, Any]] = {
    "grant-nih-r01": {
        "extract": {
            "comments": {
                "threading": True,
            }
        },
        "metadata": {
            "wordcount": {
                "method": "pandoc",
                "limits": {
                    "specific_aims": 650,
                    "research_strategy": 12000,
                },
            }
        },
    },
    "paper-nature": {
        "metadata": {
            "wordcount": {
                "method": "texcount",
                "limits": {
                    "abstract": 150,
                    "main_text": 4000,
                },
            }
        },
    },
    "blog-technical": {
        "metadata": {
            "wordcount": {
                "limits": {
                    "post": 2500,
                },
            }
        },
    },
}
