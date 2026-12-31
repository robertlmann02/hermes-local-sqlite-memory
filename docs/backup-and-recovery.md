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

Since 1.1.1, CLI and provider SQLite operations default to the configured namespace,
even for administrators. Select the exact same namespace at export and recovery.
For example, in a disposable profile with private paths:

```bash
mann-memory --admin --database source.db portability export-backup bundle --namespace alpha
mann-memory --admin --database scratch.db portability restore-sqlite bundle/memory.sqlite3 --namespace alpha
mann-memory --admin --database scratch.db portability restore-sqlite bundle/memory.sqlite3 --namespace alpha --apply
```

CLI restore previews by default. Check `affected_namespaces` and `row_counts`
(existing, incoming and replaced) before `--apply`. Use `--full` instead of
`--namespace` on both commands only for deliberate administrator-wide recovery.
The provider tool takes `full: true` and `dry_run: false` for that operation;
set `dry_run: true` explicitly for scoped tool previews, since scoped tool
restore retains its apply default. The trusted library accepts a valid full
logical snapshot into an empty database; a populated target requires `full=True`.

An active-only transfer is for moving current records. Pending corrections stay pending; it is not a recovery archive. A normal scoped export can omit protected records and dependent conversation copies to keep forgotten information out of recall. For a complete recovery copy, use authorized administrator access with history and the intended scope. Rehearse recovery in a separate profile before replacing any data.

Upgrading an older store? Start with the [read-only evidence check](legacy-recovery.md). Repair creates a separate copy and does not rewrite the original database.

For recovery, keep history and use a new bundle directory. Mann Memory 1.1.3
rehearses the rollback snapshot during preview. If replacing a record would
break a protected citation, both preview and apply refuse the operation. Keep
the original and rehearse in a disposable copy of the target. After recovery,
make a second backup and restore that backup into another disposable database.
Check both expected search results and previously forgotten examples.

Use `--active-only` for a filtered transfer, not as an archival copy. It omits
suppressed conversation copies and dependent records, including cached summaries
in workspaces with retirement history. Older filtered archives with conversations
or summaries lack the filtering marker. Re-export from the original database
with history rather than editing the manifest. Filtering does not physically
erase the original records or change earlier backups.

Legacy scoped archives must match exactly. Legacy full logical archives without
a scope checksum are rejected. Keep originals and use a matching older reader
only in an isolated empty database before making a new verified export. Do not
strip a manifest or substitute physical mode. Export rehearsal validates logical
recovery, not the identity of the sender. Archived premises must be transferred
with their history; dependent claims are retired on recovery. Invalid references,
including deleted evidence, can still prevent export. Investigate rather than
discarding records. For rollback, rehearse the pre-restore snapshot in another
empty database, check record counts and searches, then preview it against the
intended target with the same scope before applying.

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
