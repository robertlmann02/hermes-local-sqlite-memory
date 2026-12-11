# Backup, transfer, and recovery

## Choose the operation by scope

| Operation | Purpose |
| --- | --- |
| `export-jsonl` / `import-jsonl` | Logical record transfer, with import preview |
| `backup-sqlite` | Consistent SQLite snapshot |
| `export-backup` | Bundle of JSONL, SQLite snapshot, manifest, and checksums |
| `restore-sqlite` | Recover from a validated SQLite snapshot |
| `migrations` | Inspect applied schema history |

Ordinary provider portability is constrained by authorized namespaces and the
operator-selected `portability_root`. A subset caller must not receive a physical
copy of a shared database. A scoped SQLite snapshot must instead start with a
fresh schema populated only with authorized logical rows; copying the shared
file and deleting other namespaces can leave their bytes in free pages.

## Administrator and ordinary recovery

An explicitly trusted administrator can create a physical database-wide backup
and recover from a full physical archive through the library's
`backup_sqlite(..., physical=True)` and `restore_sqlite(..., physical=True)`
operations. Physical operations require administrator authority and do not accept
a namespace filter. The physical restore source contains the whole database;
recovery validates its schema and data, then applies the supported logical tables
transactionally rather than loading arbitrary archive SQL, triggers, or pages
into the live database. Results distinguish the physical source from logical
application with `physical_source` and `applied_logically`.

Ordinary recovery is namespace-scoped. It restores authorized logical records,
leaves foreign namespaces and their FTS entries unchanged, and preserves protected
rows that ordinary callers cannot replace. A restore that would break foreign
references is rejected. A read-only durable-fact grant does not permit any
portability operation.

`physical=True` is a library option, not an implied `--physical` CLI flag.
`--admin` grants trusted operator scope; it does not by itself change the archive
operation's arguments. Check installed help and operation results before recovery.

## Safe transfer workflow

1. Choose a protected transfer directory and a new output path. The immediate
   parent must be owned by the current user and not group/world-writable; ordinary
   paths must stay beneath the configured transfer root. Symlink traversal,
   hard-linked input, and overwriting an existing output are rejected.
2. Export only authorized data and inspect the reported namespace scope.
3. Check bundle manifests and SHA-256 checksums before import. A checksum detects
   changes relative to its manifest; it is not a signature or proof of authorship.
4. Preview an import with `--dry-run` and inspect duplicate IDs, content conflicts,
   relationships, and namespace remapping before using `--apply`.
5. Re-run search and inspect evidence relationships after applying.

JSONL input is bounded to 128 MiB, 1 MiB per line, and 200,000 rows. Input files
with SQLite sidecars are rejected; supply a checkpointed archive. These bounds
are safety limits, not performance guarantees.

Imported trust flags are not authenticated runtime provenance. `--overwrite` is
not a way to bypass authorization, foreign-record ownership, or reference checks.

## Restore and recovery

Use a scratch home/database to rehearse recovery. Unlike JSONL merge/import,
SQLite restore replaces the selected recoverable logical dataset, including
removal of eligible target-only rows in that scope. It validates a checkpointed
archive, captures a pre-restore snapshot while holding the write reservation,
applies the replacement in one transaction, and rebuilds affected FTS indexes.
Ordinary recovery preserves protected rows and does not expand namespace grants.
The pre-restore backup is written beside the input archive, not necessarily beside
the live database. Keep writers stopped during an operator recovery procedure
and verify the target home before restarting them. Test both successful recovery
and rollback on rejected input before relying on a backup procedure.

Use SQLite-aware snapshots rather than copying a live main file alone. WAL and
shared-memory sidecars can change what the main file represents. Do not delete
sidecars or force a restore over an unexplained integrity error.

Backups and export bundles can retain archived/deleted rows and secret-bearing
quarantine. Retention and encrypted storage are operator responsibilities. See
[data handling](privacy.md) and [troubleshooting](troubleshooting.md).
