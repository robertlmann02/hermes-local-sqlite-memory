"""Package, operator CLI and atomic plugin installation contracts."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import mann_memory
from mann_memory import cli
from mann_memory.install import install_plugin

ROOT = Path(__file__).resolve().parents[1]


class PackagingInstallationTests(unittest.TestCase):
    def test_identity_versions_resources_and_provider_entrypoint(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        self.assertEqual(project["name"], "hermes-mann-memory")
        self.assertEqual(project["version"], mann_memory.__version__)
        self.assertEqual(project["license"], "MIT")
        self.assertIn({"name": "MannIndustries"}, project["maintainers"])
        self.assertIn({"name": "Hermes Mann_Memory contributors"}, project["authors"])
        self.assertEqual(project["entry-points"]["hermes_agent.memory_providers"]["mann_memory"], "mann_memory:LocalSQLiteMemoryProvider")
        self.assertEqual((ROOT / "plugin/plugin.yaml").read_bytes(), (ROOT / "mann_memory/plugin.yaml").read_bytes())
        self.assertIn("version: " + project["version"], (ROOT / "plugin/plugin.yaml").read_text())
        self.assertEqual((ROOT / "LICENSE").read_bytes(), (ROOT / "mann_memory/LICENSE").read_bytes())
        lock = tomllib.loads((ROOT / "uv.lock").read_text())
        self.assertEqual(lock["package"][0]["version"], project["version"])

    def test_schema_discovery_does_not_initialize_or_open_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unopened.sqlite3"
            provider = mann_memory.LocalSQLiteMemoryProvider({"db_path": str(path), "namespace": "alpha"})
            schemas = provider.get_tool_schemas()
            self.assertEqual(len(schemas), 9)
            self.assertFalse(path.exists())
            self.assertFalse(provider._initialized)

    def test_installer_dry_run_does_not_create_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "not-created"
            result = install_plugin(home)
            self.assertFalse(result["applied"])
            self.assertFalse(home.exists())
            self.assertIn("permissions.py", result["files"])
            self.assertIn("portability.py", result["files"])
            self.assertIn("LICENSE", result["files"])

    def test_installer_atomically_preserves_previous_plugin_and_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / "plugins/mann_memory"
            target.mkdir(parents=True)
            (target / "__init__.py").write_text("# previous plugin\n")
            (target / "private-marker").write_text("synthetic private marker")
            config = home / "mann_memory.json"
            config.write_text('{"namespace":"alpha"}')
            result = install_plugin(home, apply=True)
            self.assertTrue(result["applied"])
            self.assertFalse(result["configuration_changed"])
            self.assertFalse(result["services_restarted"])
            backup = Path(result["backup"])
            self.assertEqual((backup / "private-marker").read_text(), "synthetic private marker")
            self.assertEqual(config.read_text(), '{"namespace":"alpha"}')
            for name in ["__init__.py", "_legacy.py", "security.py", "permissions.py", "portability.py", "reasoning.py", "plugin.yaml", "LICENSE"]:
                self.assertTrue((target / name).is_file(), name)
            if os.name == "posix":
                self.assertEqual(target.stat().st_mode & 0o777, 0o700)
                self.assertEqual((target / "__init__.py").stat().st_mode & 0o777, 0o600)

    def test_installer_failed_validation_leaves_existing_plugin_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / "plugins/mann_memory"
            target.mkdir(parents=True)
            original = b"# original stays\n"
            (target / "__init__.py").write_bytes(original)
            with patch("mann_memory.install._validate_stage", side_effect=ValueError("fixture failure")):
                with self.assertRaises(ValueError):
                    install_plugin(home, apply=True)
            self.assertEqual((target / "__init__.py").read_bytes(), original)
            self.assertFalse(list(target.parent.glob(".mann-memory-stage-*")))

    def test_installer_rejects_destination_and_lock_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            plugins = home / "plugins"
            plugins.mkdir()
            other = home / "other"
            other.mkdir()
            (plugins / "mann_memory").symlink_to(other, target_is_directory=True)
            with self.assertRaises(ValueError):
                install_plugin(home, apply=True)
            self.assertEqual(list(other.iterdir()), [])

    def test_native_registration_retains_commands_and_uses_configured_namespace(self):
        parser = argparse.ArgumentParser()
        cli.register_cli(parser)
        for command in ["status", "search", "remember", "review", "memories", "forget", "dream", "cleanup", "conclusion", "extract", "reason", "triage", "portability"]:
            self.assertIn(command, parser.format_help())
        args = parser.parse_args(["remember", "A durable synthetic fact."])
        self.assertIsNone(args.namespace)

    def _run(self, home, *arguments):
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(home),
               "HERMES_HOME": str(home), "TMPDIR": str(home), "PYTHONPATH": str(ROOT)}
        return subprocess.run([sys.executable, "-m", "mann_memory.cli", "--home", str(home), *arguments],
                              env=env, cwd=ROOT, capture_output=True, text=True, timeout=20)

    def test_standalone_cli_preserves_bound_namespace_and_reports_denial(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "mann_memory.json").write_text(json.dumps({"namespace": "alpha", "auto_dream": False}))
            stored = self._run(home, "remember", "The synthetic project uses blue diagrams.")
            self.assertEqual(stored.returncode, 0, stored.stderr)
            result = json.loads(stored.stdout)
            self.assertEqual(result["memory"]["namespace"], "alpha")
            denied = self._run(home, "remember", "Foreign synthetic fact.", "--namespace", "beta")
            self.assertNotEqual(denied.returncode, 0)
            self.assertFalse(json.loads(denied.stdout)["success"])
            bad_namespace = self._run(home, "remember", "Invalid namespace fact.", "--namespace", "")
            self.assertNotEqual(bad_namespace.returncode, 0)

    def test_explicit_operator_administration_preserves_cross_namespace_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self._run(home, "--admin", "remember", "A synthetic operator-approved fact.", "--namespace", "beta")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(json.loads(result.stdout)["memory"]["namespace"], "beta")

    def test_cli_help_does_not_create_memory_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self._run(home, "--help")
            self.assertEqual(result.returncode, 0)
            self.assertIn("Mann Memory", result.stdout)
            self.assertFalse(list(home.rglob("*.sqlite3")))


if __name__ == "__main__":
    unittest.main()
