"""Tests for CLI interface."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from docflow.cli.main import main


@pytest.fixture
def cli_runner() -> CliRunner:
    """Create a Click CLI runner."""
    return CliRunner()


def _write_config(
    tmp_path: Path,
    group_id: str = "123",
    collection_key: str | None = None,
) -> Path:
    """Write a minimal .docflow/config.yaml under tmp_path and return the path."""
    docflow_dir = tmp_path / ".docflow"
    docflow_dir.mkdir()
    cfg = docflow_dir / "config.yaml"
    body = f"""project:
  name: "T"
  type: "generic"
zotero:
  mode: "group"
  group_id: "{group_id}"
  api_key_env: "ZOTERO_API_KEY"
"""
    if collection_key is not None:
        body += f'  collection_key: "{collection_key}"\n'
    cfg.write_text(body)
    return cfg


def test_cli_help(cli_runner: CliRunner) -> None:
    """Test that CLI help works."""
    result = cli_runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "docflow" in result.output.lower()
    assert "Scholarly document workflow" in result.output


def test_cli_version(cli_runner: CliRunner) -> None:
    """Test that version command works."""
    result = cli_runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_extract_help(cli_runner: CliRunner) -> None:
    """Test extract subcommand help."""
    result = cli_runner.invoke(main, ["extract", "--help"])
    assert result.exit_code == 0
    assert "extract" in result.output.lower()


def test_zotero_help(cli_runner: CliRunner) -> None:
    """Test zotero subcommand help."""
    result = cli_runner.invoke(main, ["zotero", "--help"])
    assert result.exit_code == 0
    assert "zotero" in result.output.lower()


def test_init_help(cli_runner: CliRunner) -> None:
    """Test init command help."""
    result = cli_runner.invoke(main, ["init", "--help"])
    assert result.exit_code == 0
    assert "init" in result.output.lower()


# ---------------------------------------------------------------------------
# `docflow zotero export`
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
def test_zotero_export_help(cli_runner: CliRunner) -> None:
    result = cli_runner.invoke(main, ["zotero", "export", "--help"])
    assert result.exit_code == 0
    assert "--collection" in result.output
    assert "--format" in result.output
    assert "--output" in result.output
    for fmt in ("bibtex", "csljson", "ris"):
        assert fmt in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_to_stdout(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`docflow zotero export` with no --output writes bibtex to stdout."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    # Mock urlopen response
    resp = MagicMock()
    resp.read.return_value = b"@article{foo, title={T}}"
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    result = cli_runner.invoke(
        main, ["--config", str(cfg), "zotero", "export"]
    )
    assert result.exit_code == 0, result.output
    assert "@article{foo" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_to_file(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    resp = MagicMock()
    resp.read.return_value = b"@article{x}"
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    out = tmp_path / "refs.bib"
    result = cli_runner.invoke(
        main,
        ["--config", str(cfg), "zotero", "export", "--output", str(out)],
    )
    assert result.exit_code == 0, result.output
    assert out.exists()
    assert "@article{x}" in out.read_text()
    # stdout should be silent about the bibtex content itself
    assert "@article{x}" not in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_format_forwarded(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    resp = MagicMock()
    resp.read.return_value = b"TY  - JOUR\nER  - "
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    result = cli_runner.invoke(
        main, ["--config", str(cfg), "zotero", "export", "--format", "ris"]
    )
    assert result.exit_code == 0, result.output
    url = mock_urlopen.call_args[0][0].full_url
    assert "format=ris" in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_uses_config_default_collection(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`zotero.collection_key` from config is used when --collection is omitted."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path, collection_key="ABCD1234")

    resp = MagicMock()
    resp.read.return_value = b"@article{x}"
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    result = cli_runner.invoke(main, ["--config", str(cfg), "zotero", "export"])
    assert result.exit_code == 0, result.output
    url = mock_urlopen.call_args[0][0].full_url
    assert "/collections/ABCD1234/items" in url


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_empty_collection_overrides_config_default(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--collection ""` forces whole-group export even with a config default."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path, collection_key="ABCD1234")

    resp = MagicMock()
    resp.read.return_value = b"@article{x}"
    resp.headers = {"Total-Results": "1"}
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    result = cli_runner.invoke(
        main, ["--config", str(cfg), "zotero", "export", "--collection", ""]
    )
    assert result.exit_code == 0, result.output
    url = mock_urlopen.call_args[0][0].full_url
    assert "/collections/" not in url
    assert "/groups/123/items" in url


# ---------------------------------------------------------------------------
# `docflow zotero add-dois`
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
def test_zotero_add_dois_help(cli_runner: CliRunner) -> None:
    result = cli_runner.invoke(main, ["zotero", "add-dois", "--help"])
    assert result.exit_code == 0
    assert "DOI" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_from_stdin_dry_run(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    mock_pyz.Zotero.return_value = zot_instance

    stdin = "10.1038/nature12345\n\n# a comment\n10.1101/2023.01.01\n"
    result = cli_runner.invoke(
        main,
        ["--config", str(cfg), "zotero", "add-dois", "--dry-run"],
        input=stdin,
    )
    assert result.exit_code == 0, result.output
    # 2 DOIs, both new since library is empty
    assert "Loaded 2 DOI(s)" in result.output
    assert "Would add: 2" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_no_config_env_only(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runs without a .docflow/config.yaml when env vars are set."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    monkeypatch.setenv("ZOTERO_GROUP_ID", "999")
    # Isolate cwd so config lookup doesn't accidentally pick something up
    monkeypatch.chdir(tmp_path)

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    zot_instance.collection_items.return_value = []
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        ["zotero", "add-dois", "--collection", "BZ69VS62", "--dry-run"],
        input="10.1038/sdata.2016.44\n10.7554/eLife.71774\n",
    )
    assert result.exit_code == 0, result.output
    assert "Loaded 2 DOI(s)" in result.output

    # pyzotero.Zotero() was called with (group_id, "group", api_key)
    mock_pyz.Zotero.assert_called_once_with("999", "group", "k")


@pytest.mark.ai_generated
def test_zotero_add_dois_no_config_no_env(
    cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fails with an actionable error when neither config nor API key set."""
    monkeypatch.delenv("ZOTERO_API_KEY", raising=False)
    monkeypatch.delenv("ZOTERO_GROUP_ID", raising=False)
    monkeypatch.delenv("DOCFLOW_ZOTERO_API_KEY", raising=False)
    monkeypatch.delenv("DOCFLOW_ZOTERO_GROUP_ID", raising=False)
    monkeypatch.chdir(tmp_path)

    result = cli_runner.invoke(
        main,
        ["zotero", "add-dois", "--collection", "X", "--dry-run"],
        input="10.1/x\n",
    )
    assert result.exit_code != 0
    assert "ZOTERO_API_KEY" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_autodetects_group_from_api_key(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With only ZOTERO_API_KEY, /keys/current resolves the one group."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    monkeypatch.delenv("ZOTERO_GROUP_ID", raising=False)
    monkeypatch.delenv("DOCFLOW_ZOTERO_GROUP_ID", raising=False)
    monkeypatch.chdir(tmp_path)

    # Mock /keys/current response: one accessible group, user library denied
    keys_body = json.dumps(
        {
            "userID": 42,
            "access": {
                "user": {"library": False},
                "groups": {
                    "all": {"library": False},
                    "5111637": {"library": True, "write": True},
                },
            },
        }
    ).encode("utf-8")
    resp = MagicMock()
    resp.status = 200
    resp.read.return_value = keys_body
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    mock_urlopen.return_value = resp

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        ["zotero", "add-dois", "--collection", "BZ69VS62", "--dry-run"],
        input="10.1038/sdata.2016.44\n",
    )
    assert result.exit_code == 0, result.output
    assert "Loaded 1 DOI(s)" in result.output
    # Client was constructed against the auto-detected group
    mock_pyz.Zotero.assert_called_once_with("5111637", "group", "k")


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_classifies_biorxiv(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DOIs under 10.1101/ are classified as BIORXIV (so .vN normalises)."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    monkeypatch.setenv("ZOTERO_GROUP_ID", "999")
    monkeypatch.chdir(tmp_path)

    # An existing bioRxiv item without a version suffix
    zot_instance = MagicMock()
    zot_instance.items.return_value = [
        {"data": {"DOI": "10.1101/2023.01.15.524123"}},
    ]
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        ["zotero", "add-dois", "--dry-run"],
        input="10.1101/2023.01.15.524123.v2\n",  # same paper, different version
    )
    assert result.exit_code == 0, result.output
    # Since dedup normalises the version suffix, the DOI is treated as existing
    assert "Would add: 0" in result.output
    assert "Would skip (existing): 1" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_from_file(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)
    dois_file = tmp_path / "dois.txt"
    dois_file.write_text("10.1/one\n#skip\n10.2/two\n\n")

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        [
            "--config", str(cfg),
            "zotero", "add-dois", "--dry-run", str(dois_file),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Loaded 2 DOI(s)" in result.output


# ---------------------------------------------------------------------------
# `docflow zotero push --rules`
# ---------------------------------------------------------------------------


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_push_with_rules(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`push --rules` routes tagged citations to a different collection."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    # Prepare a citation JSON with a tagged entry
    cit_path = tmp_path / "cit.json"
    cit_path.write_text(
        json.dumps(
            {
                "source_file": "x",
                "citations": [
                    {"type": "url", "value": "https://a.example"},
                    {"type": "url", "value": "https://b.example", "tags": ["biosketch"]},
                ],
            }
        )
    )

    # Rules YAML
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(
        "default_collection: MAIN\n"
        "routes:\n"
        "  - match: {tag: biosketch}\n"
        "    collection: BIO\n"
    )

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    zot_instance.collection_items.return_value = []
    zot_instance.item_template.side_effect = lambda *a, **kw: {"itemType": "webpage"}
    zot_instance.create_items.return_value = {"successful": {"0": {"key": "K"}}, "failed": {}}
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        [
            "--config", str(cfg),
            "zotero", "push",
            "--rules", str(rules_path),
            str(cit_path),
        ],
    )
    assert result.exit_code == 0, result.output

    dests = sorted(
        call.args[0][0]["collections"][0]
        for call in zot_instance.create_items.call_args_list
    )
    assert dests == ["BIO", "MAIN"]
    zot_instance.addto_collection.assert_not_called()


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_push_per_citation_collection_field(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A per-citation ``collection`` field beats the CLI --collection flag."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    cit_path = tmp_path / "cit.json"
    cit_path.write_text(
        json.dumps(
            {
                "citations": [
                    {"type": "url", "value": "https://a.example", "collection": "PER"},
                ],
            }
        )
    )

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    zot_instance.collection_items.return_value = []
    zot_instance.item_template.return_value = {"itemType": "webpage"}
    zot_instance.create_items.return_value = {"successful": {"0": {"key": "K"}}, "failed": {}}
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        [
            "--config", str(cfg),
            "zotero", "push", "--collection", "CLI-DEFAULT",
            str(cit_path),
        ],
    )
    assert result.exit_code == 0, result.output
    zot_instance.addto_collection.assert_not_called()
    created = zot_instance.create_items.call_args.args[0][0]
    assert created["collections"] == ["PER"]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_add_dois_exits_nonzero_on_failure(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`add-dois` must exit non-zero if any item failed to push."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    monkeypatch.setenv("ZOTERO_GROUP_ID", "999")
    monkeypatch.chdir(tmp_path)

    # CrossRef lookup fails for the DOI → citation ends up in 'failed'
    import urllib.error
    mock_urlopen.side_effect = urllib.error.HTTPError(
        "https://doi.org/x", 404, "Not Found", {}, None
    )

    zot_instance = MagicMock()
    zot_instance.items.return_value = []
    mock_pyz.Zotero.return_value = zot_instance

    result = cli_runner.invoke(
        main,
        ["zotero", "add-dois", "--collection", "COL"],
        input="10.9999/nonexistent\n",
    )
    assert result.exit_code != 0, result.output
    assert "Failed: 1" in result.output
    assert "10.9999/nonexistent" in result.output


@pytest.mark.ai_generated
def test_zotero_push_exits_nonzero_on_failure(
    cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`push` must exit non-zero if any item failed to push."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    cit_path = tmp_path / "cit.json"
    cit_path.write_text(
        json.dumps({"citations": [{"type": "doi", "value": "10.9999/nope"}]})
    )

    with (
        patch("docflow.integrations.zotero.urllib.request.urlopen") as mu,
        patch("docflow.integrations.zotero.zotero") as mpyz,
    ):
        import urllib.error
        mu.side_effect = urllib.error.HTTPError(
            "u", 404, "Not Found", {}, None
        )
        zot_instance = MagicMock()
        zot_instance.items.return_value = []
        mpyz.Zotero.return_value = zot_instance

        result = cli_runner.invoke(
            main,
            ["--config", str(cfg), "zotero", "push", str(cit_path)],
        )
    assert result.exit_code != 0, result.output
    assert "Failed: 1" in result.output


# ---------------------------------------------------------------------------
# `docflow zotero list-collections` / `export-collections`
# ---------------------------------------------------------------------------


def _fake_coll(key: str, name: str, parent: str | None = None, n: int = 0) -> dict:
    return {
        "data": {"key": key, "name": name, "parentCollection": parent or False},
        "meta": {"numItems": n},
    }


@pytest.mark.ai_generated
def test_zotero_list_collections_help(cli_runner: CliRunner) -> None:
    result = cli_runner.invoke(main, ["zotero", "list-collections", "--help"])
    assert result.exit_code == 0
    assert "--parent" in result.output
    assert "--format" in result.output


@pytest.mark.ai_generated
def test_zotero_export_collections_help(cli_runner: CliRunner) -> None:
    result = cli_runner.invoke(main, ["zotero", "export-collections", "--help"])
    assert result.exit_code == 0
    for flag in ("--parent", "--output-dir", "--format", "--naming",
                 "--recursive", "--no-recursive",
                 "--skip-empty", "--keep-empty",
                 "--manifest"):
        assert flag in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_list_collections_text(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    zot = MagicMock()
    zot.all_collections.return_value = [
        _fake_coll("AAA", "BIDS and BEPs", n=18),
        _fake_coll("BBB", "BEPs", parent="AAA", n=12),
        _fake_coll("CCC", "Related", n=8),
    ]
    mock_pyz.Zotero.return_value = zot

    result = cli_runner.invoke(
        main, ["--config", str(cfg), "zotero", "list-collections"]
    )
    assert result.exit_code == 0, result.output
    assert "BIDS and BEPs" in result.output
    assert "[AAA]" in result.output
    assert "(18)" in result.output
    assert "BEPs" in result.output
    assert "Related" in result.output


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.zotero")
def test_zotero_list_collections_json(
    mock_pyz, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    zot = MagicMock()
    zot.all_collections.return_value = [_fake_coll("AAA", "Only", n=1)]
    mock_pyz.Zotero.return_value = zot

    result = cli_runner.invoke(
        main, ["--config", str(cfg), "zotero", "list-collections", "--format", "json"]
    )
    assert result.exit_code == 0, result.output
    parsed = json.loads(result.output)
    assert parsed == [
        {
            "key": "AAA", "name": "Only", "parent_key": None,
            "num_items": 1, "children": [],
        }
    ]


@pytest.mark.ai_generated
@patch("docflow.integrations.zotero.urllib.request.urlopen")
@patch("docflow.integrations.zotero.zotero")
def test_zotero_export_collections_end_to_end(
    mock_pyz, mock_urlopen, cli_runner: CliRunner, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end: two top-level collections → two .bib files + index.yaml."""
    monkeypatch.setenv("ZOTERO_API_KEY", "k")
    cfg = _write_config(tmp_path)

    zot = MagicMock()
    zot.all_collections.return_value = [
        _fake_coll("AAA", "BIDS and BEPs", n=1),
        _fake_coll("CCC", "Related", n=1),
    ]
    mock_pyz.Zotero.return_value = zot

    def _resp(txt: str) -> MagicMock:
        r = MagicMock()
        r.read.return_value = txt.encode("utf-8")
        r.headers = {"Total-Results": "1"}
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    mock_urlopen.side_effect = [_resp("@article{a}"), _resp("@article{c}")]

    out_dir = tmp_path / "bibs"
    result = cli_runner.invoke(
        main,
        [
            "--config", str(cfg),
            "zotero", "export-collections",
            "--output-dir", str(out_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out_dir / "bids-and-beps.bib").exists()
    assert (out_dir / "related.bib").exists()
    assert (out_dir / "index.yaml").exists()
    assert "Wrote 2 file(s)" in result.output
