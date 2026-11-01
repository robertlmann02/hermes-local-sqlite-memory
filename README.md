# Hermes Local SQLite Memory


**Current release: 1.0.0.**

A local-first SQLite/FTS5 memory provider for [Hermes Agent](https://hermes-agent.nousresearch.com/docs). It is designed for private self-hosted assistants that need durable memory, searchable turn history, reviewable memory proposals, namespace isolation, graph-style context, and deterministic local consolidation without a cloud memory service.

## Features

- Local SQLite database with WAL mode and FTS5 search.
- Durable memories with type, confidence, importance, status, and namespace fields.
- Synced conversation turns for searchable recall.
- Review queue: propose, list, approve, reject, archive/delete.
- Memory Guard: deterministic poisoning/secret-risk scoring quarantines suspicious proposals away from the normal pending queue.
- Graph-style workspace, peer, session, message, conclusion, and representation tables.
- Phase-1 reasoned-conclusion metadata: certainty labels (`explicit`, `deductive`, `inductive`, `abductive`), premise/evidence references, support summaries, caveats, supersession links, extraction method, and review-required flags stored in conclusion metadata without a breaking schema migration.
- Phase-2 deterministic extraction: `mann_memory_graph extract_conclusions` / `hermes mann_memory extract` captures only conservative explicit user statements and simple one-message deductive claims, with evidence links and duplicate protection.
- Phase-3 read-only reasoning context: `mann_memory_graph reason_context` / `hermes mann_memory reason` ranks evidence-backed conclusions by certainty, combines durable memories and raw message evidence, and returns `what_we_know`, `why`, `caveats`, and evidence without writing to the database.
- Phase-4 review triage: `mann_memory_graph triage_review_queue` / `hermes mann_memory triage` previews or applies conservative proposal decisions, rejecting duplicates/noise, promoting only high-confidence explicit/deductive-looking proposals, and keeping inductive/abductive items review-required.
- Deterministic local consolidation pass for repeated recent patterns.
- Opportunistic self-maintenance: cleanup + workspace/peer dreaming can run at session end without an external cron job; conservative review-queue hygiene and duplicate-memory archiving are available as explicit dry-run/apply maintenance commands.
- User-defined namespaces so different assistants/users stay separated.
- Runtime tools for store/search/context/review/forget/status/graph plus durable-memory inspection/control and portability operations.
- JSONL export/import, one-command export-backup bundles, consistent SQLite backups, restore, schema migration history, and dry-run import conflict previews.
- No vector database, embedding model, or cloud memory dependency.

## Install as a Hermes memory plugin

Copy the provider package into the active Hermes profile plugin directory:

```bash
mkdir -p ~/.hermes/plugins/mann_memory
cp mann_memory/__init__.py ~/.hermes/plugins/mann_memory/__init__.py
cp mann_memory/cli.py ~/.hermes/plugins/mann_memory/cli.py
cp plugin/plugin.yaml ~/.hermes/plugins/mann_memory/plugin.yaml
```

For named profiles, copy the same three files under `~/.hermes/profiles/<profile>/plugins/mann_memory/`. Restart the affected Hermes CLI/gateway/bot process so its memory provider and tool schema are rebuilt from the updated plugin.

Then activate it:

```bash
hermes config set memory.provider mann_memory
hermes memory status
```

Optional provider config at `$HERMES_HOME/mann_memory.json`:

```json
{
  "db_path": "$HERMES_HOME/mann-memory/memory.sqlite3",
  "namespace": "default",
  "context_limit": "8",
  "sync_turns": "true",
  "auto_propose": "true",
  "auto_dream": "true",
  "auto_dream_interval_seconds": "86400",
  "auto_dream_limit": "48",
  "assistant_handle": "default"
}
```

With `auto_dream=true`, the provider performs the same class of maintenance that an external daily cron would normally do for a single active namespace:

- reject/archive obvious smoke-test, tool-fragment, and health-check memory noise;
- ensure the configured assistant peer exists;
- run a deterministic workspace dream pass;
- run a deterministic assistant-peer dream pass;
- record the last run in workspace metadata so it does not repeat more often than `auto_dream_interval_seconds`.

This is opportunistic: it runs when Hermes calls the provider's session-end hook, so active assistants maintain themselves locally. Fleet-wide cross-host scheduling is still possible, but is no longer required for active bots.

## Integration notes for chat bridges

When a one-shot chat bridge injects Mann_Memory context into a larger prompt packet, preserve the bridge's base instructions first and truncate only the appended memory section. A bad pattern is to build the complete packet and then slice from the tail, for example `packet = packet[-MAX_PACKET_CHARS:]`; that can remove persona, identity-boundary, and room-state instructions when the memory database grows.

Recommended bridge behavior:

1. Build the base context packet with persona, room/session state, and recent turns.
2. Build the Mann_Memory/local-memory context separately.
3. Compute the remaining character budget after the base packet.
4. Append the memory context only within that remaining budget, adding an explicit truncation marker when needed.
5. Set explicit `TALK_MEMORY_DB_PATH` and namespace/profile configuration in service env files instead of relying on copied default paths.

## Tool names

- `mann_memory_store`
- `mann_memory_search`
- `mann_memory_context`
- `mann_memory_review`
- `mann_memory_forget`
- `mann_memory_manage`
- `mann_memory_graph`
- `mann_memory_portability`
- `mann_memory_status`

## CLI examples

```bash
hermes mann_memory status
hermes mann_memory remember "User prefers concise status updates." --namespace default --memory-type preference
hermes mann_memory search "concise status" --namespace default
hermes mann_memory review list --namespace default
hermes mann_memory review list --namespace default --status quarantined
hermes mann_memory memories list --namespace default --status active
hermes mann_memory memories show dlm_example1234
hermes mann_memory memories update dlm_example1234 --content "Corrected durable memory text." --memory-type fact
hermes mann_memory memories archive dlm_example1234
hermes mann_memory portability export-jsonl ~/mann-memory-export.jsonl --namespace default
hermes mann_memory portability backup-sqlite ~/mann-memory-backup.sqlite3
hermes mann_memory portability export-backup ~/mann-memory-backup-bundle --namespace default
hermes mann_memory portability migrations
hermes mann_memory portability import-jsonl ~/mann-memory-export.jsonl --dry-run
hermes mann_memory portability import-jsonl ~/mann-memory-export.jsonl --apply
hermes mann_memory portability restore-sqlite ~/mann-memory-backup.sqlite3
hermes mann_memory dream --namespace default
hermes mann_memory extract --namespace default --session-id session_123 --dry-run
hermes mann_memory extract --namespace default --session-id session_123
hermes mann_memory reason "project documentation evidence memory context" --namespace default
hermes mann_memory triage --namespace default --dry-run
hermes mann_memory triage --namespace default --apply
hermes mann_memory conclusion "The user prefers local private memory with evidence trails." \
  --namespace default \
  --certainty explicit \
  --premise message:msg_example123:"I prefer local private memory" \
  --support-summary "Directly stated by the user." \
  --extraction-method manual
hermes mann_memory cleanup --namespace default --dry-run
hermes mann_memory cleanup --namespace default --apply
```

Triage does not treat wording such as “The user …” or a person's name as evidence of attribution. High-confidence proposals still need explicit/deductive certainty metadata or `user:` evidence to qualify for automatic promotion; otherwise user-shaped claims remain pending for review. These labels are supplied metadata, not independent verification of the underlying claim.

The graph tool also exposes `cleanup`, `cleanup_hygiene`, and `self_maintain` actions for manual or integration-level maintenance. `cleanup_hygiene` defaults to dry-run and only rejects obvious duplicate/noisy pending proposals or archives duplicate active durable memories; it never auto-approves proposals and never hard-deletes memories.


## Inspecting and controlling memory contents

Use `mann_memory_manage` or the `hermes mann_memory memories ...` CLI group when an operator needs to see or correct what the provider currently remembers. The management surface is intentionally ID-based so changes are auditable and reversible at the row level.

Supported actions:

- `list` — list active, archived, deleted, or all durable memories in a namespace, with an optional substring query.
- `show` — show one memory by ID.
- `update` — replace content, category, importance, or confidence for one memory by ID.
- `archive` — remove one memory from active recall without deleting its row.
- `delete` — mark one memory deleted and remove it from active recall.

Archived and deleted memories are excluded from normal `mann_memory_search`/context recall. Use `status=all` only for operator review/audit.

## Backup, export, restore, and migration history

Use `mann_memory_portability` or the `hermes mann_memory portability ...` CLI group before moving data between profiles/hosts or before expanding memory features.

Supported actions:

- `export_jsonl` / `export-jsonl` — writes a line-delimited export with a manifest plus rows from durable memory, review, turn, and graph tables. Use `--namespace` to filter to one namespace, and `--active-only` to omit archived/deleted memories and conclusions.
- `backup_sqlite` / `backup-sqlite` — creates a consistent SQLite backup using the SQLite backup API after a WAL checkpoint.
- `export_backup` / `export-backup` — creates a portable backup bundle directory containing a JSONL export, SQLite snapshot, manifest JSON, and SHA-256 checksum file in one command.
- `migrations` — reports the local `schema_migrations` history and current schema version.
- `restore_sqlite` / `restore-sqlite` — restores the active database from a SQLite backup, writes a pre-restore backup beside the live DB, and rebuilds FTS indexes.
- `import_jsonl` / `import-jsonl` — previews or applies a JSONL import. Dry-run is the default and reports duplicate IDs plus content-level memory/proposal conflicts before anything is written.

Import behavior is conservative by default: rows with duplicate IDs or detected content conflicts are skipped unless `--overwrite` is explicitly provided. Use `--namespace <name>` during import to remap all namespaced rows into a new namespace.

## Memory Guard quarantine

Every manual proposal, auto-proposal, and direct `mann_memory_store` write is scored by a local deterministic guard before it can become durable memory. The guard flags patterns associated with:

- prompt-injection language such as ignoring or overriding system/developer/user instructions;
- possible secrets such as API keys, access tokens, or private-key material;
- cross-namespace identity contamination such as merging assistant identities;
- imperative system-instruction style memories.

Suspicious direct stores are not written to active memory. They are placed in the review queue with `status=quarantined` and guard metadata explaining the score/reasons. Normal review lists still show only `pending` items by default; inspect quarantined entries explicitly with `mann_memory_review` status `quarantined` or the CLI `--status quarantined` option.

## 1.0.0 release notes

Version 1.0.0 promotes Mann_Memory from an experimental local provider to a stable public release. This release includes the complete v2 reasoning-memory rollout:

- evidence-backed conclusion metadata and manual conclusion writing;
- deterministic extraction of explicit and simple deductive conclusions;
- read-only reason context that returns ranked claims, support, caveats, and evidence without mutating recall timestamps;
- conservative review-queue triage that rejects duplicate/noisy proposals and promotes only high-confidence safe explicit/deductive items;
- operator controls for memory inspection, archive/delete, backup/export/import/restore, migration history, cleanup hygiene, and portable export-backup bundles;
- public-safe documentation/tests and matching package/plugin version metadata.

## Development checks

Run from this repository with Hermes Agent source on `PYTHONPATH`:

```bash
PYTHONPATH=/path/to/hermes-agent python -m pytest tests -q
PYTHONPATH=/path/to/hermes-agent python -m py_compile mann_memory/__init__.py mann_memory/cli.py
```

## Privacy notes

This package stores memory locally in SQLite. Do not commit `.env` files, live memory databases, logs, profile directories, or user-specific exports. Use separate namespaces or separate Hermes profiles for distinct assistants, users, or organizations.
