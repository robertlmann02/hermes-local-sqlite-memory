# Recover archived evidence from Mann Memory 1.1.1

In 1.1.1, archiving a conclusion and then editing its source memory could leave a quotation that no longer matched. Normal recovery rejects that graph. The standalone `legacy-recovery` command inspects a **closed, checkpointed database copy** and can publish a new full logical backup. It never initializes the provider on the source, edits the source, or restores over a database.

Use a private, operator-owned directory (`mkdir -m 700 private`), an independent offline copy, and private scratch storage. Group- or world-writable parent directories are refused. Keep the original for audit. Do not copy a live main file alone or discard WAL, SHM, or journal files. Obtain a consistent snapshot first. This command expects a physical database, not a JSONL file, bundle, or scoped archive. Both inspection and repair require local OS operator authority over **all namespaces** and explicit `--admin`. Neither is a model tool.

```sh
mann-memory --admin --database ./private/old.db legacy-recovery
```

Preview uses disposable files and reports counts and flags only. `outdated_quotes` counts supported stale quotations and `affected_conclusions` counts their archived owners. `repairable: true` means the proposed backup passed a full import rehearsal. A healthy database needs no repair and produces no output file. `blocked: true` (exit 1) means do not proceed; `invalid_references: true` identifies a graph validation failure, including missing, foreign or ineligible links. Other errors such as unsafe paths, schema or FTS mismatches fail closed (exit 2). Investigate against trusted history or use a known-good earlier backup. Never bypass the checks.

After reviewing the preview, explicitly authorize publication to a **new** file:

```sh
mann-memory --admin --database ./private/old.db legacy-recovery --apply --output ./private/repaired.sqlite3
```

The command reruns validation. Only `applied: true` indicates publication. Only stale direct `type/id/quote` premises on archived conclusions pointing to an active memory in the same namespace qualify. The original premise, its position, prior integrity assessment, reason and time are retained in `metadata.legacy_recovery_history`. Unrelated premises stay in place. The conclusion stays archived, recall-blocked, unverified and review-required. No replacement quote is invented. Other invalid references block the whole operation. Protect the output like the original: it contains all namespaces and historical text.

Verify in a separate disposable database. The second command replaces **all** namespaces in that target:

```sh
mann-memory --admin --database ./private/check.db portability restore-sqlite ./private/repaired.sqlite3 --full --dry-run
mann-memory --admin --database ./private/check.db portability restore-sqlite ./private/repaired.sqlite3 --full --apply
mann-memory --admin --database ./private/check.db portability backup-sqlite ./private/verified.sqlite3 --full
```

Check current memory content and archived history before considering any migration. See [Backup and recovery](backup-and-recovery.md) for normal operations.
