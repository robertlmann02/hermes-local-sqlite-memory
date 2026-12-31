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

Bring relevant knowledge into the conversation and connect observations with
supporting evidence. Mann Memory automatically retrieves eligible durable memories;
on-demand tools can add related messages, conversation excerpts, and conclusions
so your assistant can work with the context behind a claim.

Current retrieval uses local full-text search with SQLite FTS5. The reasoning tools
support conservative extraction of explicit statements, narrow rule-based deduction,
pattern suggestions for review, and checks on evidence and selected conflicting
claims. Source references and caveats help you inspect how a conclusion was reached;
they do not turn an inference into an established fact.

These tools assemble evidence for your assistant rather than generate a separate
model-reasoned answer. Semantic retrieval and broader model-assisted inference are
future priorities, not current capabilities. The [reasoning guide](docs/reasoning.md)
explains implemented patterns and limits; the
[capability audit](docs/intelligence-capability-audit.md) preserves historical results.
In Mann Memory 1.1.3, a shared summary can distinguish two speakers who give
the same answer. If one later reports a different hometown, the other person's
independent evidence still counts. Corrections remain searchable with a review
warning, not as verified facts. An explicit forgetting decision takes priority.

The 1.1.3 source requires all nine synthetic probes to pass, including distinct
speakers, event replay, duplicate cleanup and linked forgetting. These checks
do not measure general recall accuracy or establish parity with another system.

### Replay and speaker identity

For reliable replay protection, preserve `platform_message_id` or `message_uid` when delivering a transcript again. Supported text blocks, images with text and voice transcripts are compared with the persisted user text. Matching text alone is not an event ID. Keep namespace, platform, session and authenticated speaker stable. Older receipts are reconciled only when the match is unambiguous.

Automatic context groups supported personal facts by speaker rather than treating everyone in a workspace as one person. Ambiguous personal claims may be omitted. Read-only sharing is for eligible facts, not access to private conversations or a directory of participants. Before upgrading, review [legacy recovery](docs/legacy-recovery.md) and rehearse a [backup and restore](docs/backup-and-recovery.md) in a disposable profile.

## Memory Consolidation and Dreaming

Dreaming is a configurable process that organizes accumulated knowledge and keeps
useful context available for later conversations. It gathers supported explicit
knowledge, suggests recurring patterns for review, and refreshes compact knowledge
summaries with eligible supporting evidence.

Processing is local and deterministic: dreaming organizes memory without training
or modifying the underlying AI model. With provider defaults, it runs
opportunistically at session end when the configured interval allows it, not on
a guaranteed daily schedule. You can also run it manually or invoke maintenance
through an external scheduler. See [maintenance](docs/maintenance.md) for controls,
execution triggers, and background-processing limits.

## User and Assistant Representations

Organized participant knowledge helps your assistant maintain continuity and find
information relevant to a person or project. Mann Memory connects participant
records with sessions and messages, then builds compact knowledge summaries from
eligible accepted conclusions. Supporting references remain available, and
invalidated evidence is filtered out.

Explicit knowledge and inferred conclusions remain distinguishable. User and
assistant messages also retain separate attribution: an assistant's assertion does
not establish a fact about a user. These summaries organize recorded knowledge;
they are not learned personality models. See
[reasoning and representations](docs/reasoning.md) for source eligibility and
current modeling boundaries.

## Hermes and Platform Integration

Native Hermes integration brings persistent memory into your existing assistant
workflow. Relevant knowledge can be recalled before a response, supported
conversation content synchronized, and memory maintained at session end. Memory
tools and administration commands let you inspect and manage that context.

Hermes CLI and Gateway interfaces, including Telegram, can use this integration
when supported by the installed runtime. The
[Nextcloud Talk Hermes Bridge](https://github.com/robertlmann02/nextcloud-talk-hermes-bridge)
offers a separate integration path. Named profiles retain their own Hermes homes
and configurations; the standalone CLI supports administration where native
`hermes mann_memory` commands are unavailable.

Continuity across interfaces requires intentionally configured, authorized access
to the same memory. Mann Memory does not automatically link accounts or merge
unrelated people, profiles, or conversations. Support must be validated for each
runtime and interface; provider tests alone do not establish live platform
acceptance. See [Hermes integration](docs/hermes-integration.md) for compatibility,
authentication requirements, and current identity and conversation-scope limits.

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

Help shape the next chapter of Mann Memory: more useful context, clearer connections,
and dependable continuity with privacy and control at the center. Future development
priorities build on today's capabilities:

- **Advanced contextual intelligence.** Broader evidence-supported inference and
  configurable reasoning depth.
- **Enhanced semantic retrieval.** Meaning-based search alongside lexical retrieval.
- **Richer user and assistant representations.** More expressive participant knowledge
  and directional perspectives with traceable evidence.
- **Connected knowledge across authorized platforms.** Stronger identity linking,
  conversation-scope authorization, and reliable ingestion and correction propagation.
- **Intelligent background memory processing.** Recoverable consolidation jobs with
  explicit resource controls and observable progress.
- **Continued improvements to performance, privacy, and memory management.** More
  efficient retrieval, clearer controls, and dependable administration and portability.

These are future priorities, not a list of available features or promised delivery
dates. The [capability audit](docs/intelligence-capability-audit.md) and
[pinned reference research](docs/honcho-reference-audit.md) retain detailed Honcho
comparisons, current gaps, and engineering acceptance criteria.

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

Mann Memory is open-source software developed and maintained by MannIndustries
and distributed under the [MIT License](LICENSE).

We appreciate the contributions of the open-source community, Nous Research and
the Hermes Agent community, and the SQLite project. Existing copyright and
contributor notices, including historical Hermes Mann_Memory attribution, remain
intact. Artwork provenance and font notices are documented in the
[branding asset gallery](branding/README.md).

Mann Memory is an independent MannIndustries product designed for integration
with Hermes Agent. It is not affiliated with or endorsed by Nous Research,
Honcho, or Plastic Labs.

**Remember. Understand. Evolve.**
