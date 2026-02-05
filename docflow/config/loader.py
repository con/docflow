"""Configuration file loading and validation."""

from pathlib import Path
from typing import Any


def load_config(path: Path | None = None, search_parents: bool = True) -> dict[str, Any]:
    """Load and validate .docflow/config.yaml

    Args:
        path: Explicit path to config (or search for it)
        search_parents: Walk up directory tree to find config

    Returns:
        Validated configuration dictionary

    Raises:
        FileNotFoundError: If config doesn't exist
        ValueError: If config is invalid
    """
    # Placeholder implementation
    return {}


def find_docflow_root() -> Path:
    """Find project root by searching for .docflow/ directory.

    Returns:
        Path to project root containing .docflow/ directory

    Raises:
        FileNotFoundError: If .docflow/ not found in current or parent directories
    """
    current = Path.cwd()
    for parent in [current, *current.parents]:
        docflow_dir = parent / ".docflow"
        if docflow_dir.is_dir():
            return parent
    raise FileNotFoundError("Could not find .docflow/ directory in current or parent directories")
