# Mann Memory

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="branding/banners/readme-banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="branding/banners/readme-banner-light.svg">
  <img alt="Mann Memory — Intelligent memory. Meaningful continuity. Developed and maintained by MannIndustries." src="branding/banners/readme-banner-light.png" width="1200" height="360">
</picture>

**Intelligent memory. Meaningful continuity.**

Intelligent local-first memory for AI assistants.

[![License: MIT](https://img.shields.io/badge/License-MIT-E87924.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-20252B.svg)](pyproject.toml)
[![CI](https://github.com/robertlmann02/hermes-local-sqlite-memory/actions/workflows/ci.yml/badge.svg)](https://github.com/robertlmann02/hermes-local-sqlite-memory/actions/workflows/ci.yml)

## Overview

Mann Memory is an open-source, local-first memory provider that extends Hermes
Agent with persistent knowledge storage, contextual retrieval, evidence-based
memory management, and automated memory consolidation.

Built on SQLite and FTS5, it provides lightweight storage and retrieval without
requiring an external vector database, embedding model, or cloud memory service.
It supports configurable namespaces, review workflows, memory protection
controls, structured knowledge relationships, and portable backup and recovery.

Designed for self-hosted AI environments, Mann Memory gives administrators
control over how assistant memories are stored, reviewed, retrieved, and
maintained. Retrieved content can still be sent to the model provider configured
in Hermes; local storage does not mean an entirely offline assistant.

Developed and maintained by **MannIndustries**.

**Product:** Mann Memory · **Provider/package identifier:** `mann_memory` ·
**Python distribution:** `hermes-mann-memory` · **Maintainer:** MannIndustries

## Key features

- Durable memories with types, confidence, importance, status, and namespaces.
- SQLite full-text search over memories and synchronized turn excerpts.
- Review proposals with explicit approval, rejection, and quarantine states.
- Memory Guard heuristics for suspicious instructions and possible secrets.
- Graph-style records for workspaces, participants, sessions, messages,
  conclusions, and representations, stored in SQLite rather than a graph server.
- Evidence references, certainty labels, conservative extraction, and read-only
  reasoning context. These aid inspection; they do not establish factual truth.
- Automated memory consolidation, called **dreaming** in configuration and commands.
- Memory inspection, correction, archive/delete controls, JSONL transfer,
  SQLite backups, and migration-history inspection.

## Architecture

```mermaid
flowchart TD
    H[Hermes Agent] --> P[Mann Memory provider]
    C[Operator CLI] --> P
    P --> A[Operator-bound namespace policy]
    A --> R[Search and evidence context]
    A --> W[Guarded writes and review]
    A --> T[Authorized portability]
    R --> D[(Local SQLite and FTS5)]
    W --> D
    T --> D
    T --> X[Local exports and backups]
    D --> M[Session-end consolidation]
    M --> W
    R --> H
    H --> L[Configured model provider]
```

Namespace authorization is an application-level boundary. The administrator CLI,
direct library calls, and processes that can read the database are trusted
operator surfaces, not an operating-system sandbox. See
[architecture](docs/architecture.md) and [security](SECURITY.md).

## System requirements

- Python 3.11 or later, with SQLite FTS5 support.
- Linux is the reference environment; hardened file handling and installation
  use POSIX facilities. Other platform parity is not established here.
- Hermes Agent with the memory-provider plugin API for native integration.
- A writable local data directory and enough space for the database and backups.

There is no mandatory external database or memory-service account. Check
[installation](docs/installation.md) for runtime and FTS5 validation.

## Quick start

From a reviewed checkout, install the Python package in your chosen environment:

```bash
python -m pip install .
mann-memory --help
```

For Hermes, use the complete-package installer described in
[installation](docs/installation.md), then select the provider in the intended
Hermes home:

```bash
hermes config set memory.provider mann_memory
hermes memory status
```

Restart the affected Hermes process after installation. On Hermes versions that
register provider CLI extensions, the native command is `hermes mann_memory`.
The standalone operator command is `mann-memory`; see [CLI reference](docs/cli.md).

## Installation

Do not copy only `__init__.py` and `cli.py`: the provider is a multi-module
package. The installer copies the complete package and plugin manifest. See
[installation](docs/installation.md) for dry-run and upgrade procedures.

## Configuration

Configuration lives in `$HERMES_HOME/mann_memory.json`. A minimal configuration
keeps access bound to one namespace:

```json
{
  "db_path": "$HERMES_HOME/mann-memory/memory.sqlite3",
  "namespace": "default",
  "access_mode": "namespace"
}
```

Provider defaults enable turn synchronization, session-end proposals, and
opportunistic consolidation. Review [configuration](docs/configuration.md)
before enabling the provider for sensitive conversations.

## Hermes integration

The provider supports context retrieval, turn synchronization, and session-end
maintenance. Runtime tool names retain the `mann_memory_` prefix. Native Hermes
flat-file memory and this SQLite provider are different stores; selecting a
provider is not a promise to migrate existing `MEMORY.md` or `USER.md` content.
See [Hermes integration](docs/hermes-integration.md), including chat-bridge
context budgeting and trusted attribution.

## Memory storage and retrieval

The default database is `$HERMES_HOME/mann-memory/memory.sqlite3`. SQLite tables
hold both source records and derived context; FTS5 provides lexical search. See
[memory management](docs/memory-management.md).

## Evidence and reasoning

Confidence and certainty are metadata, not independently measured probabilities
or proofs. Raw memories and retrieved evidence remain untrusted data, never
higher-priority instructions. See [evidence and reasoning](docs/reasoning.md).

The [intelligent-memory capability audit](docs/intelligence-capability-audit.md)
compares the current implementation with a pinned Honcho reference, records
executed synthetic probes and limitations, and defines incremental acceptance
gates. Deterministic evidence context is not model-assisted dialectic reasoning;
complete functional parity has not been established.

## Memory Guard

Suspicious writes can be quarantined rather than admitted to normal recall.
Quarantine may contain the original sensitive text: it is not redaction or
encryption. Inspect possible-secret content only through a trusted administrator
surface. Heuristics can miss attacks or flag benign text; they do not provide
complete prompt-injection prevention. See [Memory Guard](docs/memory-guard.md).

## Namespace management

Ordinary access defaults to the configured namespace only. Additional grants,
legacy aliases, or administrator mode require operator-controlled configuration;
model-supplied arguments cannot grant authority. A namespace label is not a user
authentication system. `read_only_namespaces` can share eligible durable facts
without writes, raw conversations, or portability. See [namespaces](docs/namespaces.md).

## Review workflows

Use the review queue to inspect proposed memories and their evidence before
approval. Triage and cleanup have preview modes; review their output before
applying changes. See [review workflow](docs/review.md).

## Automated memory consolidation

Dreaming means automated memory consolidation: deterministic local passes over
recent messages produce derived conclusions and representations. It does not
train a model. Automatic runs are opportunistic at session end, not a background
scheduler or a promise of daily execution. Existing `dream` commands and
`auto_dream` settings retain their names. See [consolidation](docs/maintenance.md).

## Backup and recovery

Use the portability operations for JSONL export/import, consistent SQLite
snapshots, and backup bundles. Distinguish namespace-scoped transfers from
administrator physical backups of the shared database. Preview imports and test
restores in an isolated environment. See [backup and recovery](docs/backup-and-recovery.md).

## Privacy and security

No encryption is implemented by Mann Memory. Protect the database, WAL files,
exports, logs, and backups with operating-system permissions and appropriate
encrypted storage. Archive/delete changes recall eligibility; it is not a
secure-erasure guarantee. See [privacy](PRIVACY.md) and
[data handling](docs/privacy.md).

## CLI examples

```bash
hermes mann_memory status
hermes mann_memory remember "Documentation examples use synthetic data." --namespace default
hermes mann_memory search "documentation" --namespace default
hermes mann_memory review list --namespace default
hermes mann_memory cleanup --namespace default --dry-run
hermes mann_memory extract --namespace default --dry-run
hermes mann_memory reason "documentation" --namespace default
```

Use the standalone command when your Hermes version does not register provider
subcommands. Select a standalone target with `mann-memory --home /path/to/hermes-home status`.
For exact flags, run `mann-memory --help` or the relevant subcommand's
`--help`. See [CLI reference](docs/cli.md).

## Troubleshooting

Check the selected Hermes home, configured namespace grants, SQLite FTS5 support,
and installed package version before changing settings. Use isolated synthetic
data when reproducing failures; do not attach live databases to public issues.
See [troubleshooting](docs/troubleshooting.md).

## Documentation

| Guide | Scope |
| --- | --- |
| [Installation](docs/installation.md) | Package, plugin, runtime checks, upgrades |
| [Configuration](docs/configuration.md) | Provider settings and defaults |
| [Architecture](docs/architecture.md) | Components, data flow, trust boundaries |
| [Hermes integration](docs/hermes-integration.md) | Lifecycle hooks and chat bridges |
| [Memory management](docs/memory-management.md) | Tables, FTS5, SQLite lifecycle |
| [Reasoning](docs/reasoning.md) | Attribution, conclusions, reasoning limits |
| [Memory Guard](docs/memory-guard.md) | Heuristics and quarantine |
| [Namespaces](docs/namespaces.md) | Grants, aliases, administrator access |
| [Review workflow](docs/review.md) | Proposals, triage, correction |
| [Maintenance](docs/maintenance.md) | Dreaming and maintenance |
| [Backup and recovery](docs/backup-and-recovery.md) | Transfers, snapshots, restore |
| [Data handling](docs/privacy.md) | Retention and exposure checklist |
| [CLI reference](docs/cli.md) | Operator commands and tool names |
| [Troubleshooting](docs/troubleshooting.md) | Diagnosis without exposing live data |
| [Development](docs/development.md) | Source layout and verification |

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security concerns according to
[SECURITY.md](SECURITY.md). Use synthetic examples, not live memory exports.
Historical changes are recorded in [CHANGELOG.md](CHANGELOG.md).
Future presentation changes must follow the [brand guidelines](docs/BRAND_GUIDELINES.md)
and [documentation style guide](docs/documentation-style-guide.md).
See the [branding asset gallery](branding/README.md) for approved logo variations.

**Remember. Understand. Evolve.**

## License

[MIT](LICENSE). Copyright and contributor attribution are preserved in the license.

## Acknowledgments

Thanks to the Hermes Mann_Memory contributors, Nous Research and the Hermes
Agent community, and the SQLite project. Mann Memory is an independent
integration for Hermes Agent, not affiliated with or endorsed by Nous Research.
