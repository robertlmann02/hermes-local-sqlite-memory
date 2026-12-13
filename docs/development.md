# Development

## Source layout

The `mann_memory` package contains the public provider facade, compatibility
engine, focused permission/security/database/portability/reasoning modules, and
operator CLI. `plugin/plugin.yaml` is the Hermes manifest. `scripts/` contains
installation support. Tests use synthetic records to exercise provider behavior
and security boundaries.

Keep public imports and the `mann_memory_*` runtime identifiers compatible unless
a deliberate compatibility change is documented. Do not change the MIT license
or remove existing contributor credit when refactoring modules.

## Local checks

Create a virtual environment, install the package and pytest, and use the Hermes
source/runtime required by the test suite:

```bash
python -m pip install -e .
python -m pip install pytest
PYTHONPATH=/path/to/hermes-agent python -m pytest tests -q
python -m compileall -q mann_memory
python scripts/check_docs.py
```

Use a disposable HOME, HERMES_HOME, and temporary directory for tests. Never point
a regression test at a live profile or let a test launch a gateway or contact a
model provider merely to validate SQLite behavior.

## Review checklist

- Test actual row ownership for IDs and every graph reference, not just labels.
- Exercise missing, invalid, aliased, and foreign namespaces.
- Test writes, updates, imports, approvals, and derived-data paths against guards.
- Distinguish authenticated runtime provenance from caller-supplied metadata.
- Test failed transactions and verify foreign rows remain unchanged.
- Inspect scoped SQLite artifacts for foreign bytes, not only visible rows.
- Test retired-source behavior in retrieval and consolidation.
- Keep imports previewable and recovery non-destructive.
- Check local Markdown links, anchors, fences, CLI examples, and the README diagram.

Use [CONTRIBUTING.md](../CONTRIBUTING.md) for contribution expectations. Add only
synthetic fixtures and public-safe examples; do not copy private operations notes
or environment-specific deployment claims into the repository.
