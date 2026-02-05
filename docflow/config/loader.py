"""Configuration file loading and validation."""

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from docflow.config.schema import DOCUMENT_TYPE_DEFAULTS, DocflowConfig


class ConfigNotFoundError(FileNotFoundError):
    """Raised when configuration file cannot be found."""

    pass


def find_docflow_root(start_path: Path | None = None) -> Path:
    """Find project root by searching for .docflow/ directory.

    Args:
        start_path: Directory to start search from (defaults to current directory)

    Returns:
        Path to project root containing .docflow/ directory

    Raises:
        ConfigNotFoundError: If .docflow/ not found in current or parent directories
    """
    current = start_path or Path.cwd()
    for parent in [current, *current.parents]:
        docflow_dir = parent / ".docflow"
        if docflow_dir.is_dir():
            return parent
    raise ConfigNotFoundError(
        "Could not find .docflow/ directory in current or parent directories.\n"
        "Initialize a new project with: docflow init"
    )


def load_config(
    path: Path | None = None, search_parents: bool = True
) -> DocflowConfig:
    """Load and validate .docflow/config.yaml

    Args:
        path: Explicit path to config file (or None to search for it)
        search_parents: Walk up directory tree to find .docflow/config.yaml

    Returns:
        Validated DocflowConfig object

    Raises:
        ConfigNotFoundError: If config doesn't exist
        ValidationError: If config is invalid
        ValueError: If config file is empty or malformed
    """
    # Determine config file path
    if path:
        config_path = Path(path)
    elif search_parents:
        try:
            root = find_docflow_root()
            config_path = root / ".docflow" / "config.yaml"
        except ConfigNotFoundError:
            # Fall back to looking for config.yaml in current directory (legacy support)
            config_path = Path.cwd() / "config.yaml"
            if not config_path.exists():
                raise ConfigNotFoundError(
                    "Configuration file not found. "
                    "Create .docflow/config.yaml or run: docflow init"
                )
    else:
        config_path = Path.cwd() / ".docflow" / "config.yaml"

    if not config_path.exists():
        raise ConfigNotFoundError(
            f"Configuration file not found: {config_path}\n"
            "Create it with: docflow init"
        )

    # Load YAML
    try:
        with open(config_path) as f:
            raw_config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in {config_path}: {e}")

    if not raw_config:
        raise ValueError(f"Configuration file is empty: {config_path}")

    # Apply document-type-specific defaults
    config_dict = _apply_document_type_defaults(raw_config)

    # Override from environment variables
    config_dict = _apply_env_overrides(config_dict)

    # Validate with Pydantic
    try:
        config = DocflowConfig(**config_dict)
    except ValidationError as e:
        raise ValidationError(f"Configuration validation failed:\n{e}")

    return config


def _apply_document_type_defaults(config: dict[str, Any]) -> dict[str, Any]:
    """Apply document-type-specific defaults to configuration.

    Args:
        config: Raw configuration dictionary

    Returns:
        Configuration with defaults applied
    """
    if "project" not in config:
        return config

    doc_type = config["project"].get("type")
    if not doc_type or doc_type not in DOCUMENT_TYPE_DEFAULTS:
        return config

    # Deep merge defaults
    defaults = DOCUMENT_TYPE_DEFAULTS[doc_type]
    merged = _deep_merge(defaults, config)
    return merged


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep merge two dictionaries, with override taking precedence.

    Args:
        base: Base dictionary
        override: Override dictionary

    Returns:
        Merged dictionary
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _apply_env_overrides(config: dict[str, Any]) -> dict[str, Any]:
    """Apply environment variable overrides to configuration.

    Environment variables follow pattern: DOCFLOW_<SECTION>_<KEY>
    Example: DOCFLOW_ZOTERO_GROUP_ID overrides config.zotero.group_id

    Args:
        config: Configuration dictionary

    Returns:
        Configuration with environment overrides applied
    """
    # Zotero API key from environment
    if "zotero" in config:
        api_key_env = config["zotero"].get("api_key_env", "ZOTERO_API_KEY")
        if api_key_env and api_key_env in os.environ:
            # Store the key but don't expose it in config
            # This will be retrieved later when needed
            pass

    # Other environment overrides
    env_mappings = {
        "DOCFLOW_LOG_LEVEL": ("output", "logs", "level"),
        "DOCFLOW_ZOTERO_GROUP_ID": ("zotero", "group_id"),
        "DOCFLOW_ZOTERO_COLLECTION_KEY": ("zotero", "collection_key"),
    }

    for env_var, path in env_mappings.items():
        if env_var in os.environ:
            _set_nested_value(config, path, os.environ[env_var])

    return config


def _set_nested_value(
    d: dict[str, Any], path: tuple[str, ...], value: Any
) -> None:
    """Set a nested dictionary value using a path tuple.

    Args:
        d: Dictionary to modify
        path: Tuple of keys representing path
        value: Value to set
    """
    for key in path[:-1]:
        if key not in d:
            d[key] = {}
        d = d[key]
    d[path[-1]] = value


def get_zotero_api_key(config: DocflowConfig) -> str | None:
    """Get Zotero API key from environment variable.

    Args:
        config: DocflowConfig object

    Returns:
        API key from environment, or None if not set

    Raises:
        ValueError: If Zotero is not configured
    """
    if not config.zotero:
        raise ValueError("Zotero not configured in config.yaml")

    api_key_env = config.zotero.api_key_env
    return os.environ.get(api_key_env)


def validate_config(config_path: Path | None = None) -> bool:
    """Validate configuration file without loading.

    Args:
        config_path: Path to config file (or None to auto-detect)

    Returns:
        True if valid, False otherwise
    """
    try:
        load_config(config_path)
        return True
    except (ConfigNotFoundError, ValidationError, ValueError) as e:
        print(f"Configuration validation failed: {e}")
        return False
