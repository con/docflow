"""Basic package tests."""

import pytest

import docflow


def test_version() -> None:
    """Test that version is defined."""
    assert docflow.__version__
    assert isinstance(docflow.__version__, str)
    assert docflow.__version__.count(".") >= 2  # At least X.Y.Z format


def test_imports() -> None:
    """Test that key modules can be imported."""
    from docflow import config
    from docflow import cli
    from docflow import extract
    from docflow import integrations

    assert config is not None
    assert cli is not None
    assert extract is not None
    assert integrations is not None
