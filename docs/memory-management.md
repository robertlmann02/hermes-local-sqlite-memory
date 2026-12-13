# Memory management and storage

## Location and records

The default database is `$HERMES_HOME/mann-memory/memory.sqlite3`. A trusted
operator can select `db_path`. Parent directories, the database, and associated
SQLite files are sensitive even when the provider is not running.

| Record group | Purpose |
| --- | --- |
| `memories` | Durable typed memories and their recall status |
| `turns` | Synchronized conversation excerpts |
| `review_queue` | Pending, approved, rejected, and quarantined proposals |
| `workspaces`, `peers`, `memory_sessions`, `messages` | Namespace and conversation relationships |
| `conclusions`, `representations` | Derived claims, supporting metadata, summarized context |
| `schema_migrations` | Applied schema history |

FTS5 indexes support lexical retrieval. They are derived indexes, not a separate
vector store. Index reconstruction cannot recover missing source rows.

## SQLite behavior

WAL mode allows readers and writers to coexist, but SQLite still serializes
writes. Lock timeouts, disk exhaustion, interrupted processes, and filesystem
semantics matter. Prefer a local filesystem whose SQLite locking behavior is
understood; do not assume a synchronized folder behaves like a local disk.

Use application backup operations for a consistent snapshot. Copying only the
main database while a WAL exists can miss committed changes. Do not delete WAL
or shared-memory sidecars to clear an error.

## Recall eligibility and retention

Archive and delete controls change status and normal recall eligibility. Source
messages, derived conclusions, representations, indexes, transfer files, and
older backups require separate consideration. Removing one active row is not a
promise to erase every copy of its text.

Logical retention is not physical sanitization. SQLite freed pages, journals,
WAL, filesystem snapshots, and backups can retain bytes. Hermes Local Mann Memory does not
implement database encryption or guaranteed secure erasure.

Use [backup and recovery](backup-and-recovery.md) for maintenance and [data handling](privacy.md)
for an exposure checklist. Never edit migration history to conceal a mismatch.
