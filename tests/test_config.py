"""Tests for configuration loading."""

import pytest
from pathlib import Path

from docflow.config import load_config
from docflow.config.loader import find_docflow_root


def test_load_config_empty() -> None:
    """Test that load_config returns a dict."""
    config = load_config(search_parents=False)
    assert isinstance(config, dict)


def test_find_docflow_root_not_found() -> None:
    """Test that find_docflow_root raises when .docflow/ not found."""
    # Save current directory
    import os
    original_cwd = os.getcwd()

    try:
        # Change to root directory where .docflow/ definitely doesn't exist
        os.chdir("/tmp")
        with pytest.raises(FileNotFoundError, match="Could not find .docflow"):
            find_docflow_root()
    finally:
        # Restore original directory
        os.chdir(original_cwd)
