# Changelog

## 1.1.3

- Keep forgotten evidence out of recall after scoped recovery and preserve pending corrections in active-only transfers.
- Preview legacy evidence problems without changing the source. Administrators can create a repaired recovery copy.
- Recognize replayed structured events, reconcile eligible legacy receipts and normalize native memory line endings.
- Attribute personal claims to their supported speakers and avoid repeating the same fact in automatic context.

## 1.1.2

- Refuse scoped restores that would detach protected evidence. Rehearse the
  rollback snapshot during preview and publish completed bundles together.
- Filter retired conversation copies from active-only transfers. Older filtered
  archives containing conversations or summaries require a fresh export.
- Detach stale citations on edits, including historical claims and proposals.
  Keep pending corrections searchable without reinstating an obsolete proof.
- Commit proposal approval, derived records and search updates together.
- Recognize Hermes platform and transcript identifiers on retries. Match native
  entries after trimming their edges and omit restored mirrors from prefetch.
- Attribute shared summaries to authenticated speakers, select peers before
  limiting results and check indexed property conflicts beyond recent records.
  Preserve dotted versions, decimal values and domains in explicit statements.

## 1.1.1

- Match SQLite recovery to the archive scope. Preview affected workspaces and
  counts before applying. Validate exports against a disposable recovery target
  and preserve historical references without reviving archived evidence.
- Mirror committed Hermes replacements and removals by exact entry. Withdraw
  obsolete conclusions, label unsupported edits and keep disputed source facts
  out of known context.
- Index retired evidence instead of pausing recall at 1,001 records. Distinguish
  duplicate cleanup from forgetting and follow linked messages to their turns.
- Commit each synchronized turn with its messages and search entries. Use stable
  event IDs for retries, filter before limiting and group by authenticated speaker.
- Require all nine executed intelligence probes. The historical audit remains
  pinned; unsupported capabilities are not counted as passes.

## Documentation update — 2026-12-13

- Present Mann Memory as an independent MannIndustries product with a benefit-led
  introduction, a clearer installation path, and distinct user-facing sections.
- Clarify verified extraction, evidence context, limited deduction and induction,
  peer representations, consolidation triggers, and platform integration boundaries.
- Consolidate privacy disclosures while preserving detailed security controls,
  historical capability findings, and pinned third-party comparative research.
- Expand permanent editorial standards for feature verification, neutral examples,
  release notes, contribution guidance, and preservation of approved branding.
- Preserve visual assets, technical identifiers, package versions, and application
  behavior. This documentation update does not publish a software release.

## 1.1.0

### Added

- Add operator-bound namespace grants, explicit administrator configuration,
  read-only durable-fact sharing, strict identifiers, and opt-in legacy aliases.
- Add a standalone `mann-memory` operator CLI while preserving native
  `hermes mann_memory` commands.
- Add a complete-package plugin installer with preview, backup, atomic promotion,
  and rollback on promotion failure; it does not change configuration or restart Hermes.
- Add fifteen focused guides and security, privacy, and contribution policies.
- Add a commit-pinned intelligent-memory/Honcho capability audit, native Hermes
  and Talk lifecycle gap analysis, and milestone acceptance gates.
- Add offline assembled-provider capability probes with explicit passed, failed,
  unsupported, and untested results. Record duplicate-survivor recall, synced
  turn-copy forgetting, subject distinction, and replay gaps rather than treating
  existing regression tests or similarly named tools as full functional parity.
  This audit increment does not change provider code, schemas, or deployment.

### Changed

- Rename the product presentation to **Hermes Local Mann Memory**, preserving
  repository URLs, package/provider/CLI identifiers, storage paths, and memory data.
- Separate the provider into focused security, permissions, database, portability,
  reasoning, and lifecycle modules while preserving public identifiers.
- Use the configured bound namespace when CLI `--namespace` is omitted; reject
  explicitly empty or invalid namespace values.
- Keep automated consolidation deterministic and local, with preview-only hygiene
  in automatic maintenance and explicit apply controls for operator cleanup.
- Replace deployment-specific instructions and examples with general documentation
  and synthetic project-documentation examples.

### Fixed

- Accept Hermes' `sync_turn(..., messages=..., turn_author=...)` API and preserve
  generic author metadata and participant handles for shared-chat compatibility.
- Remove person-specific promotion prefixes; claim wording alone cannot qualify a
  proposal for approval. Cover preview/apply decisions with regression tests.
- Check evidence eligibility and retired-source relationships before treating
  derived content as supported recall.
- Close SQLite connections when transaction admission fails and create new data
  directories with restrictive permissions without changing existing ancestors.
- Preserve bounded import candidate previews and report existing-row conflicts,
  while redacting quarantined candidate content for ordinary callers.

### Security

- Bind namespace authorization to operator policy; tool arguments and metadata
  cannot grant administrator authority.
- Harden persistence screening, trusted runtime attribution, evidence validation,
  and namespace-scoped logical transfers.
- Restrict read-only sharing to eligible durable facts, excluding writes, raw
  conversations, derived raw conversation context, and portability.
- Enable GitHub private vulnerability reporting and document the private reporting route.

## 1.0.0 - 2026-07-27

Mann Memory reached 1.0.0 after the reasoning-memory implementation and compatibility checks across multiple Hermes profiles and a chat bridge.

### Changed

- Promote package, plugin, and lock metadata to `1.0.0`.
- Sanitize public test/documentation examples by removing personal/private fixture references.
- Correct plugin manifest version metadata so Hermes profile deployments report the same provider version as the Python package.
- Document profile-specific install paths and multi-profile compatibility.
- Keep conservative `cleanup_hygiene` maintenance for review queues and duplicate active-memory archiving.
- Preserve durable-memory inspection/control through `mann_memory_manage` and CLI `hermes mann_memory memories ...`.
- Preserve JSONL export/import, consistent SQLite backup/restore, schema migration history, dry-run import conflict previews, and one-command export-backup bundles through `mann_memory_portability`.
- Preserve local-first operation with SQLite/FTS5, namespace isolation, review workflow, Memory Guard quarantine, graph context, and opportunistic self-maintenance.

### Added

- Add structured, evidence-backed conclusion metadata without a breaking schema migration.
- Add certainty/reasoning labels (`unspecified`, `explicit`, `deductive`, `inductive`, `abductive`), normalized premise references, support summaries, caveats, supersession links, extraction methods, and review-required flags for graph conclusions.
- Extend `mann_memory_graph add_conclusion` and CLI `hermes mann_memory conclusion ...` to write the new metadata safely.
- Mark deterministic dream conclusions as inductive, review-required, and premise-linked to source message IDs.
- Add deterministic conclusion extraction with `mann_memory_graph extract_conclusions` and CLI `hermes mann_memory extract`, including namespace/session/peer filters, limit control, dry-run preview, duplicate protection, and regression coverage.
- Add read-only evidence-backed context assembly with `mann_memory_graph reason_context` and CLI `hermes mann_memory reason QUERY`; ranked results include `what_we_know`, `why`, `caveats`, evidence references, durable memories, messages, and turns without mutating usage timestamps.
- Add conservative review-queue triage with `mann_memory_graph triage_review_queue` and CLI `hermes mann_memory triage --dry-run|--apply`.
- Historical triage rejects duplicate, low-quality, irrelevant, or stale proposals; its initial promotion patterns use high-confidence explicit/deductive-looking proposals, while inductive/abductive proposals remain pending. Version 1.1.0 adds trusted evidence requirements rather than treating these patterns as proof.
- Add/maintain regression coverage for reasoning metadata storage and sanitization, extraction dry-run/duplicate behavior, read-only reason-context ranking/evidence/caveats, triage dry-run/apply behavior, promoted memory/conclusion outputs, kept-review proposals, namespace isolation, cleanup hygiene, memory management, and portability operations.

## 0.1.8 - 2026-06-23

### Added

- Add conservative `cleanup_hygiene` maintenance for review queues: dry-run by default, apply rejects duplicate, low-quality, or irrelevant pending proposals without auto-approving anything.
- Add duplicate active-memory cleanup that archives duplicate durable memories instead of hard-deleting them.
- Add CLI `hermes mann_memory cleanup --dry-run|--apply` and graph action support for operator-controlled cleanup.
- Add regression coverage for duplicate proposal rejection, transcript/task-fragment cleanup, and duplicate memory archiving.
- Document safe chat-bridge context-packet integration so large memory results do not displace base instructions and identity boundaries.

## 0.1.7 - 2026-06-15

### Added

- Add one-command `export_backup` portability action that creates a portable backup bundle containing JSONL export, SQLite snapshot, manifest, and SHA-256 checksums.
- Add CLI `hermes mann_memory portability export-backup ...` for operator-friendly backup creation.
- Add regression coverage that verifies bundle files, manifest metadata, and checksums are produced.

## 0.1.6 - 2026-06-15

### Added

- Add `mann_memory_portability` for JSONL export, consistent SQLite backup, schema migration history, SQLite restore, and JSONL import.
- Add CLI `hermes mann_memory portability ...` commands, including dry-run import previews with duplicate/conflict summaries.
- Add `schema_migrations` table and migration-history reporting for portability/audit readiness.
- Rebuild FTS indexes after JSONL import or SQLite restore so restored memories are immediately searchable.
- Add regression coverage for JSONL export/import preview/apply, SQLite backup/restore, and migration-history reporting.

## 0.1.5 - 2026-06-15

### Added

- Add `mann_memory_manage` for operator visibility/control of durable memory contents: list, show, update, archive, and delete by ID.
- Add CLI `hermes mann_memory memories ...` commands for memory inspection and correction.
- Keep archived/deleted rows out of normal recall while allowing explicit audit with `status=all`.
- Add regression coverage for namespace-isolated listing, show, update, archive, and all-status audit listing.

## 0.1.4 - 2026-06-09

### Changed

- Rename the provider/package/CLI identity from `local_sqlite_memory` to `mann_memory`, using Mann Memory branding for a consistent Hermes memory-provider name.
- Update install/config examples to use `memory.provider = mann_memory`, `$HERMES_HOME/mann_memory.json`, and `$HERMES_HOME/mann-memory/memory.sqlite3`.

## 0.1.3 - 2026-06-09

### Added

- Add deterministic Memory Guard scoring for manual proposals, auto-proposals, and direct memory-store writes.
- Quarantine suspicious memory candidates with `status=quarantined` and guard metadata instead of mixing them into the normal pending review queue.
- Detect prompt-injection language, possible secrets, cross-namespace identity contamination, and imperative system-instruction style memories.
- Add review-list status filtering for quarantined proposals plus CLI `--status quarantined` support.
- Add regression tests covering quarantine, normal proposals, direct-store quarantine, and session-end auto-proposal quarantine.

## 0.1.2 - 2026-06-07

### Added

- Add built-in opportunistic self-maintenance so active assistant instances can perform housekeeping and workspace/peer automated consolidation from the provider's session-end hook.
- Add provider config for `auto_dream`, `auto_dream_interval_seconds`, `auto_dream_limit`, and `assistant_handle`.
- Add graph tool actions `cleanup` and `self_maintain` for manual/integration-level maintenance.
- Add regression tests for automatic session-end consolidation, low-quality content cleanup, and peer representation refresh.

## 0.1.1 - 2026-06-07

### Changed

- Allow user-defined memory namespaces in the provider configuration schema by removing the fixed namespace choices list while still sanitizing namespace values internally.
- Add package `__version__` and bump package/plugin metadata to 0.1.1.
- Add a regression test that verifies the namespace config field remains open-ended for multi-assistant deployments.
