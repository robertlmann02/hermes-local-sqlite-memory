# Architecture

Mann Memory is an independent MannIndustries product implemented as an embedded
SQLite memory provider, not a hosted service. Its public Python identifier is
`mann_memory`; Hermes discovers the provider through the plugin package and manifest.

## Responsibilities

- **Provider:** Hermes lifecycle hooks, context prefetch, tool dispatch, and
  operator-controlled configuration.
- **Permissions:** bind namespace grants and check record ownership before
  ID-addressed operations and referenced graph relationships.
- **Security:** deterministic Memory Guard checks and protected provenance at
  persistence boundaries.
- **Reasoning:** conclusion metadata, evidence inspection, extraction, triage,
  and derived context.
- **Database:** SQLite initialization, connection handling, migration history,
  FTS indexes, and non-destructive maintenance.
- **Portability:** logical transfers, consistent snapshots, manifests, and restore.
- **Compatibility engine:** retained implementation behind focused mixins. The
  facade preserves existing provider and tool identifiers.

The README's [architecture diagram](../README.md#architecture) shows logical data
flow. The operator CLI is a trusted entry point; ordinary provider tools are
scoped by a policy fixed outside model arguments.

## Data flow

Turn synchronization can persist excerpts and participant/session/message records.
A direct write passes guard checks before it becomes active; proposals enter the
review workflow. Retrieval combines eligible stored content with source evidence.
Retrieval is deterministic and lexical, using SQLite FTS5 rather than embeddings
or a semantic/hybrid ranker. Session-end consolidation produces derived records
locally through bounded rules, not model-based reasoning. Portability moves
selected logical data or an explicitly authorized physical snapshot.

## Trust boundaries

A retrieved record is data, even when it contains imperative text, role labels,
or a claimed certainty. It must not override system or operator instructions.
Runtime attribution is useful only when the embedding application supplied it
through a trusted lifecycle boundary. Imported metadata is not proof of origin.

Namespace checks protect ordinary application operations. Same-user file access,
arbitrary Python, direct SQLite access, and administrator operations are outside
that boundary. Use separate operating-system identities or other deployment
controls when callers must not share that trust.

See [storage](memory-management.md), [evidence](reasoning.md), and [SECURITY.md](../SECURITY.md).
