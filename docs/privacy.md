# Data handling and retention

[PRIVACY.md](../PRIVACY.md) summarizes the privacy model. This guide is an operator
checklist, not a promise about Hermes, a model provider, or a chat platform.

## What may be retained

Depending on enabled hooks and explicit tools, the database can contain durable
facts/preferences, conversation excerpts, participant identifiers, session and
message records, proposals, guard reasons, conclusions, evidence quotes, and
derived representations. It is not necessarily a complete transcript archive.

Defaults enable turn sync, session-end proposals, and consolidation. Disable
`sync_turns`, `auto_propose`, and `auto_dream` individually if those automatic paths
are not appropriate. Explicit tools remain available. Review native Hermes
memory, session storage, and bridge logging separately.

## Where copies may exist

- The SQLite main file, WAL, shared-memory files, journals, and freed pages.
- JSONL exports, SQLite snapshots, bundles, and pre-restore backups.
- Application/bridge logs, shell history, terminal scrollback, and test artifacts.
- Filesystem snapshots and external backup services.
- Hermes prompts and the configured model provider's systems after retrieval.

Hermes Local Mann Memory does not implement encryption. Use restricted filesystem access and
appropriate encrypted storage. Do not put secrets in CLI arguments: shell history
and process listings can expose them before any guard sees the text.

## Retention procedure

1. Inventory source records, derived records, native Hermes stores, and backups.
2. Disable unwanted future capture paths and restart the affected provider.
3. Archive/delete or correct records through the authorized management surface.
4. Inspect linked conclusions and representations, then verify normal recall.
5. Apply a separate retention policy to transfers, logs, and backups.

Logical removal is not secure erasure. Filesystem snapshots, WAL, and old backups
may retain content. Where credential exposure is possible, rotate the credential;
deleting a memory is not enough.

Never attach a real database, export, private conversation, or credential-bearing
log to a public issue. Use a minimal synthetic reproducer.
