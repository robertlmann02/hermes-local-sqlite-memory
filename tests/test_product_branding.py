"""Protect product presentation without renaming compatibility identifiers."""
from pathlib import Path
import subprocess
import sys
import tomllib

from mann_memory import LocalSQLiteMemoryProvider

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "Hermes Local Mann Memory"


def test_product_name_and_compatibility_metadata():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert (ROOT / "README.md").read_text().startswith(f"# {PRODUCT}\n")
    assert project["description"].startswith(f"{PRODUCT}:")
    assert project["name"] == "hermes-mann-memory"
    assert project["scripts"]["mann-memory"] == "mann_memory.cli:main"
    for relative in ("plugin/plugin.yaml", "mann_memory/plugin.yaml"):
        manifest = (ROOT / relative).read_text()
        assert manifest.startswith("name: mann_memory\n")
        assert f'description: "{PRODUCT}:' in manifest


def test_provider_presentation_retains_tool_names():
    provider = LocalSQLiteMemoryProvider()
    assert provider.system_prompt_block().startswith(PRODUCT)
    names = {schema["name"] for schema in provider.get_tool_schemas()}
    assert "mann_memory_store" in names
    assert "mann_memory_search" in names
    assert "mann_memory_status" in names
    assert all(name.startswith("mann_memory_") for name in names)


def test_standalone_help_uses_product_name():
    result = subprocess.run(
        [sys.executable, "-m", "mann_memory.cli", "--help"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert PRODUCT in result.stdout
    assert "usage: mann-memory" in result.stdout
