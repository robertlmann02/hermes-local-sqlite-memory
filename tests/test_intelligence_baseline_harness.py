"""Harness correctness, not a promise that the reported capabilities pass."""
import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def baseline(monkeypatch, tmp_path):
    path = Path(__file__).resolve().parents[1] / "benchmarks" / "intelligence_baseline.py"
    spec = importlib.util.spec_from_file_location("intelligence_baseline", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.tempfile, "tempdir", str(tmp_path))
    return module


def test_report_counts_match_results_and_reference_is_explicitly_untested(baseline, tmp_path):
    report = baseline.run()
    rows = report["mann_memory"]["results"]
    counts = report["mann_memory"]["counts"]
    assert len({row["capability"] for row in rows}) == len(rows)
    assert sum(counts.values()) == len(rows)
    for status, count in counts.items():
        assert count == sum(row["status"] == status for row in rows)
    assert counts["error"] == 0
    assert all(row["basis"] == "static_source_audit" for row in rows if row["status"] == "unsupported")
    assert all(row["basis"] == "executed_synthetic_probe" for row in rows if row["status"] != "unsupported")
    assert report["unsupported_inventory_reference"] == "https://github.com/robertlmann02/hermes-local-sqlite-memory/tree/0ead8e9b0294b6b64b3b59b9c9617ab52355178e"
    assert all(row["status"] == "passed" for row in rows[:5])
    assert report["honcho"]["status"] == "untested"
    assert report["functional_parity"] == "not_established"
    assert report["synthetic"] is True
    assert str(tmp_path) not in json.dumps(report)
    assert not list(tmp_path.iterdir())


def test_probe_exception_is_sanitized_error_not_expected_gap(baseline, monkeypatch):
    def explode(root):
        raise RuntimeError("SENSITIVE-SYNTHETIC-MARKER: must not enter report")
    monkeypatch.setattr(baseline, "PROBES", (("broken_fixture", explode, "fixture error"),))
    report = baseline.run()
    assert report["mann_memory"]["counts"]["error"] == 1
    assert report["mann_memory"]["counts"]["failed"] == 0
    row = report["mann_memory"]["results"][0]
    assert row["error_type"] == "RuntimeError"
    assert "SENSITIVE-SYNTHETIC-MARKER" not in json.dumps(report)


@pytest.mark.parametrize("check,expected", [(False, 0), (True, 1)])
def test_cli_check_exposes_failures_without_faking_reference(baseline, monkeypatch, capsys, check, expected):
    monkeypatch.setattr(baseline, "PROBES", (("synthetic_missing_behavior", lambda root: False, "not satisfied"),))
    monkeypatch.setattr("sys.argv", ["intelligence_baseline.py"] + (["--check"] if check else []))
    assert baseline.main() == expected
    report = json.loads(capsys.readouterr().out)
    assert report["mann_memory"]["counts"]["failed"] == 1
    assert report["honcho"]["status"] == "untested"
