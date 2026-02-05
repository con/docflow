"""Tests for configuration loading."""

import os
import tempfile
from pathlib import Path

import pytest
import yaml

from docflow.config import (
    ConfigNotFoundError,
    DocflowConfig,
    find_docflow_root,
    get_zotero_api_key,
    load_config,
    validate_config,
)


@pytest.fixture
def temp_project() -> Path:
    """Create a temporary project directory with .docflow/."""
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)
        docflow_dir = project_root / ".docflow"
        docflow_dir.mkdir()
        yield project_root


@pytest.fixture
def minimal_config(temp_project: Path) -> Path:
    """Create a minimal valid config file."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "project": {
            "name": "Test Project",
            "type": "generic",
        }
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)
    return config_path


@pytest.fixture
def full_config(temp_project: Path) -> Path:
    """Create a full config file with all sections."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "project": {
            "name": "ANNOTATE R01 Grant",
            "type": "grant-nih-r01",
            "description": "Test grant proposal",
        },
        "sync": {
            "google_drive": {
                "enabled": True,
                "remote": "gdrive:Test Folder/",
                "local_path": "gdrive/",
                "patterns": ["*.docx", "!~$*.docx"],
            }
        },
        "zotero": {
            "mode": "group",
            "group_id": "1234567",
            "collection_key": "ABCD1234",
            "api_key_env": "ZOTERO_API_KEY",
        },
        "extract": {
            "comments": {
                "sources": ["gdrive/*.docx"],
                "threading": True,
                "alert_regex": "@reviewer",
                "output_format": "json",
            }
        },
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)
    return config_path


def test_find_docflow_root(temp_project: Path) -> None:
    """Test finding .docflow/ directory."""
    # Should find from project root
    os.chdir(temp_project)
    root = find_docflow_root()
    assert root == temp_project

    # Should find from subdirectory
    subdir = temp_project / "subdir" / "nested"
    subdir.mkdir(parents=True)
    os.chdir(subdir)
    root = find_docflow_root()
    assert root == temp_project


def test_find_docflow_root_not_found() -> None:
    """Test that find_docflow_root raises when .docflow/ not found."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        with pytest.raises(
            ConfigNotFoundError, match="Could not find .docflow/ directory"
        ):
            find_docflow_root()


def test_load_minimal_config(minimal_config: Path, temp_project: Path) -> None:
    """Test loading minimal valid configuration."""
    os.chdir(temp_project)
    config = load_config()

    assert isinstance(config, DocflowConfig)
    assert config.project.name == "Test Project"
    assert config.project.type == "generic"


def test_load_full_config(full_config: Path, temp_project: Path) -> None:
    """Test loading full configuration."""
    os.chdir(temp_project)
    config = load_config()

    assert isinstance(config, DocflowConfig)
    assert config.project.name == "ANNOTATE R01 Grant"
    assert config.project.type == "grant-nih-r01"
    assert config.zotero is not None
    assert config.zotero.group_id == "1234567"
    assert config.zotero.collection_key == "ABCD1234"
    assert config.extract.comments.threading is True


def test_load_config_explicit_path(minimal_config: Path) -> None:
    """Test loading config from explicit path."""
    config = load_config(path=minimal_config, search_parents=False)

    assert isinstance(config, DocflowConfig)
    assert config.project.name == "Test Project"


def test_load_config_not_found() -> None:
    """Test that load_config raises when config not found."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        with pytest.raises(ConfigNotFoundError, match="Configuration file not found"):
            load_config(search_parents=False)


def test_load_config_empty_file(temp_project: Path) -> None:
    """Test that empty config file raises ValueError."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_path.write_text("")

    os.chdir(temp_project)
    with pytest.raises(ValueError, match="Configuration file is empty"):
        load_config()


def test_load_config_invalid_yaml(temp_project: Path) -> None:
    """Test that invalid YAML raises ValueError."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_path.write_text("invalid: yaml: content:\n  - [unclosed")

    os.chdir(temp_project)
    with pytest.raises(ValueError, match="Invalid YAML"):
        load_config()


def test_load_config_missing_required_field(temp_project: Path) -> None:
    """Test that missing required fields raise ValidationError."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "zotero": {
            "group_id": "123",
        }
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    os.chdir(temp_project)
    with pytest.raises(Exception):  # ValidationError or pydantic error
        load_config()


def test_config_validation_invalid_mode(temp_project: Path) -> None:
    """Test that invalid Zotero mode raises ValidationError."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "project": {"name": "Test", "type": "generic"},
        "zotero": {
            "mode": "invalid_mode",  # Should be 'group' or 'personal'
            "group_id": "123",
        },
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    os.chdir(temp_project)
    with pytest.raises(Exception):  # ValidationError
        load_config()


def test_config_validation_invalid_output_format(temp_project: Path) -> None:
    """Test that invalid output format raises ValidationError."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "project": {"name": "Test", "type": "generic"},
        "extract": {
            "comments": {
                "output_format": "invalid_format",  # Should be json, md, or csv
            }
        },
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    os.chdir(temp_project)
    with pytest.raises(Exception):  # ValidationError
        load_config()


def test_document_type_defaults(temp_project: Path) -> None:
    """Test that document-type-specific defaults are applied."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_data = {
        "project": {
            "name": "NIH Grant",
            "type": "grant-nih-r01",
        }
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    os.chdir(temp_project)
    config = load_config()

    # Check that NIH R01 defaults are applied
    assert config.extract.comments.threading is True
    assert config.metadata.wordcount.method == "pandoc"
    assert config.metadata.wordcount.limits["specific_aims"] == 650
    assert config.metadata.wordcount.limits["research_strategy"] == 12000


def test_env_override_zotero_group_id(
    minimal_config: Path, temp_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that environment variable overrides Zotero group_id."""
    # Set environment variable
    monkeypatch.setenv("DOCFLOW_ZOTERO_GROUP_ID", "9999999")

    # Add minimal zotero config
    config_path = temp_project / ".docflow" / "config.yaml"
    with open(config_path) as f:
        config_data = yaml.safe_load(f)
    config_data["zotero"] = {
        "mode": "group",
        "group_id": "1234567",
    }
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    os.chdir(temp_project)
    config = load_config()

    # Should use environment variable value
    assert config.zotero is not None
    assert config.zotero.group_id == "9999999"


def test_env_override_log_level(
    minimal_config: Path, temp_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that environment variable overrides log level."""
    monkeypatch.setenv("DOCFLOW_LOG_LEVEL", "DEBUG")

    os.chdir(temp_project)
    config = load_config()

    assert config.output.logs.level == "DEBUG"


def test_get_zotero_api_key(
    full_config: Path, temp_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test getting Zotero API key from environment."""
    monkeypatch.setenv("ZOTERO_API_KEY", "test_api_key_12345")

    os.chdir(temp_project)
    config = load_config()

    api_key = get_zotero_api_key(config)
    assert api_key == "test_api_key_12345"


def test_get_zotero_api_key_not_set(full_config: Path, temp_project: Path) -> None:
    """Test getting Zotero API key when not set."""
    os.chdir(temp_project)
    config = load_config()

    api_key = get_zotero_api_key(config)
    assert api_key is None


def test_get_zotero_api_key_no_config(minimal_config: Path, temp_project: Path) -> None:
    """Test getting Zotero API key when Zotero not configured."""
    os.chdir(temp_project)
    config = load_config()

    with pytest.raises(ValueError, match="Zotero not configured"):
        get_zotero_api_key(config)


def test_validate_config_valid(minimal_config: Path, temp_project: Path) -> None:
    """Test validating a valid config."""
    os.chdir(temp_project)
    assert validate_config() is True


def test_validate_config_invalid(temp_project: Path, capsys) -> None:
    """Test validating an invalid config."""
    config_path = temp_project / ".docflow" / "config.yaml"
    config_path.write_text("invalid: [yaml")

    os.chdir(temp_project)
    assert validate_config() is False

    # Check that error message was printed
    captured = capsys.readouterr()
    assert "validation failed" in captured.out.lower()


def test_legacy_config_yaml_support() -> None:
    """Test that legacy config.yaml (not in .docflow/) is supported."""
    # Create temp directory WITHOUT .docflow/ for legacy support
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)

        # Create config.yaml in project root (legacy location)
        config_path = project_root / "config.yaml"
        config_data = {
            "project": {
                "name": "Legacy Project",
                "type": "generic",
            }
        }
        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        os.chdir(project_root)
        config = load_config()

        assert config.project.name == "Legacy Project"
