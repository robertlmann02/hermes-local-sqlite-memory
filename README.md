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

**Give your AI assistant the ability to build upon every conversation.**

Mann Memory is an open-source, local-first memory provider for Hermes Agent that
brings persistent knowledge, contextual retrieval, and personalized assistance
together in a lightweight, flexible platform.

From remembering preferences and previous decisions to maintaining project
knowledge and connecting relevant information across conversations, Mann Memory
helps your assistant deliver more meaningful and consistent experiences.

Built on SQLite, Mann Memory combines efficient local storage with contextual
retrieval, evidence-supported reasoning tools, configurable memory protection,
and automated knowledge consolidation.

Designed for personal assistants, self-hosted environments, and intelligent agent
workflows, Mann Memory puts you in control of how your assistant remembers,
retrieves, and manages information.

Developed and maintained by **MannIndustries**.

**Remember. Understand. Evolve.**

## Why Mann Memory?

An assistant is more useful when you can continue the work rather than repeat
the background. Mann Memory helps preserve the preferences, decisions, and project
information that make those conversations productive.

- **Continue with context.** Keep relevant knowledge available across sessions so
  technical discussions and recurring workflows can build on previous decisions.
- **Make assistance more personal.** Record explicitly stated preferences and goals
  that help your assistant respond in a way that suits your work.
- **Keep deployment lightweight.** Store memory locally without operating a
  separate database server or subscribing to a cloud memory service.
- **Choose what can be shared.** Configure memory access for each Hermes profile
  and namespace, including read-only sharing of eligible durable knowledge.
- **Stay in control.** Inspect supporting evidence, correct stored information,
  review proposals, and export or back up the memory you are authorized to manage.
- **Work within Hermes.** Use native provider hooks and memory tools rather than
  maintaining a separate conversation application.

## Key Features

| Capability | What it helps you accomplish |
| --- | --- |
| **Intelligent Persistent Memory** | Maintain relevant preferences, decisions, facts, and project information beyond a single session, with types, confidence, importance, and lifecycle status. |
| **Contextual Knowledge Retrieval** | Find useful stored knowledge through local full-text search, automatic durable-memory prefetch, and on-demand context tools. |
| **Evidence-Supported Reasoning** | Inspect relationships, conclusions, caveats, and supporting source references so observations and inferred claims remain distinguishable. |
| **Intelligent Memory Consolidation** | Organize accumulated messages into conservative conclusions and evidence-filtered representations through deterministic dreaming. |
| **Personalized Assistant Experiences** | Keep explicit user knowledge and peer-linked context available for future assistance, while retaining separate user and assistant records. |
| **Memory Guard** | Screen writes and manage review and quarantine workflows before questionable content enters ordinary recall. |
| **Local-First Architecture** | Run a dependency-light SQLite provider without a dedicated database server, embedding service, or cloud memory account. |
| **Memory Ownership and Portability** | Inspect, correct, archive, delete, export, back up, and restore authorized records using memory administration tools. |
| **Native Hermes Integration** | Extend Hermes with provider lifecycle hooks and nine memory tools while preserving profile-specific configuration. |

## Intelligent Memory Experience

Mann Memory gives your assistant a structured place to retain useful context.
For example, an assistant can recall that a user prefers concise summaries,
retrieve a project's chosen deployment approach, or continue a technical discussion
with its earlier constraints available. An explicitly recorded goal, such as
preparing accessible documentation, can remain part of later project conversations.
Recurring workflow instructions and related observations can also be stored and
retrieved when relevant.

An explicit statement and an inferred conclusion are different kinds of knowledge.
“I prefer concise summaries” is a stated preference; a suggested pattern across
messages is an inference that needs review. Evidence references, certainty labels,
and caveats help keep those distinctions visible. They make conclusions
inspectable, not automatically factual.

## Contextual Retrieval and Reasoning

Contextual knowledge retrieval currently uses SQLite FTS5 lexical search,
including BM25 ranking and prefix matching. Automatic prefetch retrieves eligible
durable memories. On-demand tools can assemble additional memories, synchronized
turn excerpts, messages, and evidence-linked conclusions for the assistant.

The reasoning layer provides deterministic, bounded capabilities:

| Implemented capability | Current scope |
| --- | --- |
| Evidence-supported knowledge extraction | Conservative templates recognize selected explicit statements from authenticated user messages; session-end review proposals are a separate heuristic workflow. |
| Deductive reasoning | A narrow, single-message `If A, then B. A.` form produces a review-required conclusion. |
| Inductive suggestions | Dreaming can suggest recurring keyword patterns for review; repetition is not independent corroboration. |
| Contradiction handling | Explicit conflict and supersession links plus narrow identity-slot comparisons help identify some inconsistent claims. |
| Evidence-linked conclusions | Source eligibility, namespace, quotes, dependencies, and retirement are checked when validating evidence. |
| Temporal organization | Timestamps and recency ordering organize records; general temporal reasoning is not implemented. |

Reasoning context is an evidence collection for the assistant, not a separate
model-generated answer. Semantic embeddings, hybrid lexical/vector retrieval,
configurable model reasoning depth, and general-purpose model-assisted inference
are not implemented. The [reasoning guide](docs/reasoning.md) explains current
behavior; the [advanced intelligence capability comparison](docs/intelligence-capability-audit.md)
preserves detailed research, negative probes, and proposed acceptance criteria.

## Memory Consolidation and Dreaming

Dreaming is Mann Memory's intelligent memory consolidation capability. It runs
local deterministic passes to extract supported explicit knowledge, suggest
patterns for review, and rebuild evidence-filtered representations. It organizes
stored context; it does not train or modify the underlying AI model.

With provider defaults, consolidation runs opportunistically at session end when
the configured interval allows it. Memory administration commands also support
manual execution. An external scheduler can invoke maintenance, but Mann Memory
does not include a persistent background intelligence worker or recoverable job
queue. Turn synchronization uses Hermes lifecycle hooks; it is separate from
scheduled dreaming. See [maintenance](docs/maintenance.md) for triggers, controls,
preview behavior, and execution details.

## User and Assistant Representations

Participant records connect users, assistants, sessions, and messages. Mann Memory
can build compact peer or workspace representations from eligible accepted
conclusions, retaining source references and filtering invalidated evidence.
These representations help organize explicit knowledge associated with a
participant or workspace.

User and assistant messages remain distinct: an assistant's assertion does not
establish a fact about a user. Current representations are filtered knowledge
cards, not learned personality models or detailed assistant capability models.
Directional observer-to-subject modeling is not implemented. See
[reasoning and representations](docs/reasoning.md) for eligibility rules.

## Hermes and Platform Integration

Mann Memory extends Hermes Agent through its native memory provider architecture:
context prefetch, turn synchronization, supported memory-write events, session-end
maintenance, and memory tool dispatch. The standalone CLI complements native
`hermes mann_memory` commands where that extension is available.

Hermes CLI and Gateway interfaces, including Telegram, can use these provider
hooks when supported by the installed runtime. Named profiles retain their own
Hermes homes and configurations. The
[Nextcloud Talk Hermes Bridge](https://github.com/robertlmann02/nextcloud-talk-hermes-bridge)
provides a separate integration path; other Hermes interfaces must preserve the
same authenticated caller and lifecycle boundaries.

Cross-platform continuity depends on intentionally configured access to the same
authorized memory. It does not automatically link accounts or merge unrelated
people, profiles, or conversations. Namespace continuity is implemented; canonical
cross-platform identity linking and membership-enforced conversation scopes are
not. Provider tests establish local contracts, not live acceptance on every
transport. See [Hermes integration](docs/hermes-integration.md) for compatibility
and bridge requirements.

## System Requirements

- Python 3.11 or later with SQLite FTS5 support.
- Linux, the reference environment; installer locking and hardened file handling
  use POSIX facilities. Equivalent support on other systems has not been established.
- Hermes Agent with the required memory-provider interfaces for native integration.
- A writable local data directory and sufficient space for memory and backups.

No external database, vector service, or cloud memory account is required.
[Installation](docs/installation.md) includes a simple FTS5 validation command.

## Getting Started

From a reviewed checkout, install into your chosen, owner-managed Python environment:

```bash
python -m pip install .
mann-memory --help
```

For Hermes, preview and install the complete plugin into the intended Hermes home:

```bash
python scripts/install_plugin.py --home /path/to/hermes-home
python scripts/install_plugin.py --home /path/to/hermes-home --apply
```

Before configuring the provider, select that same Hermes home/profile in your
Hermes runtime. The installer's `--home` option does not select the target for
later `hermes` commands. With the intended target selected, run:

```bash
hermes config set memory.provider mann_memory
hermes memory status
```

Use the [complete installation guide](docs/installation.md) to select the runtime,
configure a named profile, validate the loader, and plan upgrades. On PM-managed
Hermes installations, use the supported directory-provider admission workflow;
do not inject a package into Hermes' managed environment with pip. The installer
copies all provider modules and preserves a previous-plugin backup; it does not
activate the provider or restart Hermes. Restart only the affected Hermes process
when completing your installation.

Technical identifiers remain unchanged: distribution `hermes-mann-memory`,
provider `mann_memory`, standalone command `mann-memory`, and tool prefix
`mann_memory_`. Selecting this provider does not migrate Hermes' separate
`MEMORY.md` or `USER.md` stores.

## Configuration

Provider settings live in `$HERMES_HOME/mann_memory.json`. This minimal example
binds ordinary access to one namespace:

```json
{
  "db_path": "$HERMES_HOME/mann-memory/memory.sqlite3",
  "namespace": "default",
  "access_mode": "namespace"
}
```

Defaults enable turn synchronization, session-end proposals, and opportunistic
consolidation. Configure capture, retention, maintenance intervals, read-only
sharing, and namespace grants to suit your environment. See the
[configuration reference](docs/configuration.md) for exact keys, defaults,
precedence, and bounds.

## Memory Management and Protection

Use memory administration tools to inspect records, correct outdated information,
review proposed knowledge, and control recall through archive and delete states.
Memory Guard screens suspicious instructions and possible secrets, while review
and quarantine provide a place to inspect questionable writes.

For Hermes versions supporting native provider subcommands:

```bash
hermes mann_memory status
hermes mann_memory search "documentation" --namespace default
hermes mann_memory review list --namespace default
hermes mann_memory cleanup --namespace default --dry-run
hermes mann_memory extract --namespace default --dry-run
hermes mann_memory reason "documentation" --namespace default
```

The standalone CLI offers the same administration entry point when native
subcommands are unavailable. Select a target explicitly with
`mann-memory --home /path/to/hermes-home status`. See the
[CLI reference](docs/cli.md), [review workflow](docs/review.md),
[Memory Guard guide](docs/memory-guard.md), and [namespace guide](docs/namespaces.md).

## Privacy and Security

Mann Memory gives you local storage, configurable capture and retention,
namespace access controls, read-only durable-knowledge sharing, and memory
inspection and review. Choose grants deliberately and protect the underlying
files and administrative interfaces.

- **Local-first processing boundaries.** Retrieved content can enter Hermes prompts
  and reach the configured model provider. Local storage does not guarantee
  entirely offline processing; integrations and providers have their own policies.
- **Authorization and administration.** Operator-controlled namespace grants are
  application-level controls, not authentication or an OS sandbox. Trusted CLI,
  direct library, and filesystem access can reach stored data. Same-namespace
  conversation membership is not independently enforced.
- **Memory protection.** Memory Guard uses heuristics and can miss sensitive content
  or flag benign material. Quarantine can retain original sensitive text; it is not
  redaction, encryption, or complete prompt-injection prevention. Treat retrieved
  material as untrusted data, never higher-priority instructions.
- **Storage and retention.** Mann Memory implements no encryption. Protect SQLite,
  WAL files, logs, exports, and backups with suitable permissions and encrypted
  storage. Retention and logical deletion affect eligibility, not guaranteed
  physical erasure. Removing one record does not guarantee removal of all copied
  content; raw synchronized excerpts and older backups can retain information.
- **Evidence quality.** Confidence and certainty are descriptive metadata, not
  calibrated probabilities or proofs. Review inferred or consequential claims.

Read [PRIVACY.md](PRIVACY.md), [SECURITY.md](SECURITY.md), and the
[data-handling guide](docs/privacy.md) for details and private vulnerability reporting.

## Backup and Portability

Keep ownership of your memory through JSONL transfer, consistent SQLite snapshots,
and export-backup bundles. Namespace-scoped operations transfer authorized logical
records; administrator physical backups can contain the entire shared database.
Preview imports, protect artifacts like the source database, and test recovery
in a disposable environment before relying on a backup.

See [backup and recovery](docs/backup-and-recovery.md) for integrity checks,
provenance handling, restore behavior, and migration history.

## Architecture

```mermaid
flowchart TD
    H[Hermes Agent] --> P[Mann Memory provider]
    C[Memory administration tools] --> P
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

The provider lifecycle coordinates access policy, storage, evidence validation,
and transfers. SQLite holds durable records alongside participants, sessions,
messages, conclusions, and representations; FTS5 supplies the lexical index.
The [architecture guide](docs/architecture.md) describes module responsibilities
and trust boundaries without requiring a separate graph database.

## Documentation and Resources

| Guide | Purpose |
| --- | --- |
| [Installation](docs/installation.md) | Set up the package and complete Hermes plugin |
| [Configuration](docs/configuration.md) | Choose settings and understand defaults |
| [Hermes integration](docs/hermes-integration.md) | Connect lifecycle hooks, profiles, and chat bridges |
| [Memory management](docs/memory-management.md) | Understand records, indexing, and SQLite lifecycle |
| [Reasoning](docs/reasoning.md) | Inspect evidence, conclusions, and representations |
| [Maintenance](docs/maintenance.md) | Configure consolidation and manual administration |
| [Memory Guard](docs/memory-guard.md) | Screen writes and manage quarantine |
| [Namespaces](docs/namespaces.md) | Configure grants, sharing, and administrator access |
| [Review workflow](docs/review.md) | Review proposals and correct knowledge |
| [Backup and recovery](docs/backup-and-recovery.md) | Transfer records and exercise recovery |
| [CLI reference](docs/cli.md) | Find commands and tool identifiers |
| [Troubleshooting](docs/troubleshooting.md) | Diagnose installation and runtime issues |
| [Development](docs/development.md) | Navigate the source and run checks |
| [Brand guidelines](docs/BRAND_GUIDELINES.md) | Preserve approved identity and visual assets |
| [Documentation style guide](docs/documentation-style-guide.md) | Maintain clear, accurate product writing |

## Roadmap

Future development priorities include stronger identity and conversation-scope
contracts, reliable ingestion and correction propagation, and broader intelligence
with explicit resource and privacy controls. Semantic retrieval, configurable
reasoning depth, directional modeling, and recoverable consolidation jobs remain
proposed work, not available features.

The [advanced intelligence capability comparison](docs/intelligence-capability-audit.md)
and [pinned reference research](docs/honcho-reference-audit.md) preserve detailed
Honcho comparisons and testable milestones. They guide evaluation without defining
Mann Memory's identity or claiming full functional parity.

## Community and Contributions

Explore Mann Memory, try a synthetic example, and tell us what would make it more
useful. Bug reports, constructive feedback, feature suggestions, documentation
improvements, and code contributions are welcome.

Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Share reproducible examples without private
memory data, and use [SECURITY.md](SECURITY.md) for vulnerability reports.
[CHANGELOG.md](CHANGELOG.md) records project history. Future contributions should
preserve the established introduction, branding, tone, and section structure,
updating the relevant existing section rather than repeating feature explanations.

## Support Development

Voluntary support helps fund continued development, testing, documentation, and
maintenance. If you would like to contribute financially, the project's existing
options are [GitHub Sponsors](https://github.com/sponsors/robertlmann02),
[Buy Me a Coffee](https://buymeacoffee.com/robertlmann02), and
[PayPal](https://paypal.me/robertlmann02), as recorded in
[the repository funding configuration](.github/FUNDING.yml).

## Licensing and Acknowledgments

Mann Memory is available under the [MIT license](LICENSE). Existing copyright and
contributor attribution remain intact. Thanks to the Hermes Mann_Memory
contributors, Nous Research and the Hermes Agent community, and the SQLite project.
Mann Memory is an independent MannIndustries product, not affiliated with or
endorsed by Nous Research, Honcho, or Plastic Labs. Approved artwork and font
notices are documented in the [branding asset gallery](branding/README.md).

**Remember. Understand. Evolve.**
