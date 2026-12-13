# Troubleshooting

Start with the selected runtime, Hermes home, provider configuration, and a
synthetic example. Do not use production content to debug a loader failure.

## Provider or command not found

- Confirm the Python environment running Hermes and the one used for installation.
- Confirm the complete plugin package and `plugin.yaml` are in the intended home's
  `plugins/mann_memory/` directory. A two-file copy is incomplete.
- Restart the affected process after code/configuration changes.
- Native CLI extension discovery depends on Hermes version. Check
  `mann-memory --help` as the standalone operator entry point.

## Error response compatibility

When validating a Hermes runtime, check denied operations as well as successful
ones. The provider's standalone fallback returns `success: false` with an `error`
field. Some Hermes `tools.registry.tool_error` versions return an `error` field
without `success`; callers that require that key can fail while handling an
otherwise denied request. Compare the installed helper's response contract before
interpreting a `KeyError: 'success'` as a permission bypass. Run standalone and
native-runtime checks separately; a passing standalone suite is not full native
compatibility. Do not weaken access controls to accommodate an error-format mismatch.

## No FTS5 module

Run the in-memory [installation probe](installation.md#choose-the-runtime-and-target)
with the actual runtime interpreter. Use a Python/SQLite build with FTS5; changing
a different system `sqlite3` executable may not change Python's linked library.

## Missing or stale recall

Check the bound namespace, grants, record status, query terms, and evidence
eligibility. Quarantined/archived/deleted records are not ordinary recall. FTS5
is lexical, so semantically similar wording may not match. Confirm a write
actually returned a persisted record rather than only an assistant statement.

## Namespace or permission denied

Check operator configuration, strict identifier syntax, and actual record
ownership. A requested namespace or supplied record ID cannot expand grants.
Inventory older identifiers before adding explicit compatibility aliases. Do not
switch a shared assistant to administrator mode as a blanket workaround.

## Database locked or recovery failure

Identify concurrent writers and available disk space. Preserve the database and
sidecars; do not delete WAL files. Use an isolated backup copy for investigation.
Inspect operation errors before retrying a restore or import. A partial file copy
is not necessarily a valid SQLite snapshot.

## No automatic consolidation

Check `auto_dream`, the recorded run interval, and whether the session-end hook
actually ran. Passing one day does not trigger a job by itself. A manual `dream`
run writes data; it is not a harmless status check.

## Reporting a bug

Include package/Hermes/Python versions, the failing command shape, a redacted
error, and a minimal synthetic reproducer. Do not attach live databases, tokens,
private identifiers, or conversation logs. See [CONTRIBUTING.md](../CONTRIBUTING.md)
and [SECURITY.md](../SECURITY.md).
