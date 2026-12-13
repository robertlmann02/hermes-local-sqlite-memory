# Documentation style guide

## Product identity and established presentation

Use **Mann Memory** for the product and **MannIndustries** for its developer and
maintainer. Follow the [brand guidelines](BRAND_GUIDELINES.md) for approved artwork,
colors, typography, positioning, and attribution.

- Primary slogan: **Intelligent memory. Meaningful continuity.**
- Secondary slogan: **Remember. Understand. Evolve.**
- Positioning: **Intelligent local-first memory for AI assistants.**

Preserve the approved README visual header and product introduction. Future feature
work should refine the appropriate existing section, not replace the introduction,
redesign branding, or append repetitive engineering commentary. Keep technical
identifiers, commands, configuration keys, repository URLs, historical release
names, licensing, and legitimate contributor credit intact.

## Audience, voice, and benefits

Write for prospective users first and administrators second. Use professional,
confident, welcoming English: explain what someone can accomplish before describing
the implementation. Prefer concrete benefits to component lists. For example,
“Keep project decisions available across sessions” explains the value of durable
records more clearly than a list of table names.

Use clear headings, concise paragraphs, and neutral examples. Avoid defensive
wording, exaggerated intelligence claims, aggressive fundraising, personal deployment
stories, assignment terminology, and unsupported superlatives. Contribution guidance
should invite participation while explaining necessary quality and privacy checks.

## Consistent terminology

| User-facing wording | Precise meaning to retain in technical guides |
| --- | --- |
| Intelligent persistent memory | Durable local records with lifecycle metadata |
| Contextual knowledge retrieval | Current SQLite FTS5 lexical retrieval; not semantic embeddings |
| Connected knowledge and relationships | SQLite graph-style records and evidence references |
| Configurable memory access controls | Operator-bound namespace grants and read-only sharing |
| Evidence-supported knowledge extraction | Conservative deterministic extraction with source checks |
| Intelligent memory consolidation | Deterministic dreaming and representation rebuilding |
| Memory protection and review | Screening, proposals, and quarantine workflows |
| Memory ownership and data portability | Authorized JSONL transfer, SQLite snapshots, and restore |
| Memory administration tools | Standalone and native provider CLI commands |
| Advanced intelligence capability comparison | Pinned third-party capability audit and acceptance criteria |

Use exact technical terminology wherever it is needed to configure, debug, or
contribute. Terminology must clarify behavior, not conceal its scope.

## Feature verification and experimental work

Ground every capability claim in current source and executable evidence. Distinguish
source inspection, synthetic regression, native runtime integration, and live
platform acceptance. Passing tests do not establish every advertised capability;
historical counts and benchmarks must remain labeled with their original context.

Keep explicit facts, inferred conclusions, confidence metadata, and verified evidence
distinct. Traceable evidence does not establish truth or calibrated certainty.
Describe narrow deduction, induction, contradiction handling, and representations
at their implemented scope. Do not imply semantic or hybrid retrieval, configurable
reasoning depth, directional modeling, or recoverable workers until implemented
and validated. Label experimental capabilities and proposed roadmap items explicitly,
with prerequisites and known limitations; never list plans as available features.

Dreaming consolidates memory, not model weights. State actual triggers and whether
scheduling is internal or external. Integration claims must name their verified
boundary: provider hooks are not proof of live Telegram or Talk operation, and
cross-platform continuity does not authenticate or merge users automatically.

## Organization and repetition

The README introduces the product, explains benefits, shows a concise getting-started
path, and links to deeper guides. Each section has one purpose. Keep implementation
mechanics in architecture/developer guides, detailed commands in administration
guides, and detailed third-party comparisons in dedicated audit documents.

Consolidate material security disclosures in privacy/security sections. Link to those
sections from task-specific guidance when needed; do not copy the same warning into
every feature description. Add new information to the relevant existing section
instead of duplicating the introduction, feature list, or architecture explanation.

## Privacy, examples, and security transparency

Use synthetic records and generic paths such as `/path/to/hermes-home`. Never publish
real credentials, memory databases, exports, transcripts, private profiles, personal
assistant configurations, private hostnames, or confidential infrastructure. Preserve
legitimate author attribution rather than treating it as unintended personal data.

Lead privacy explanations with available controls, then clearly state their limits:
local-first storage is not necessarily offline processing; configured model providers
can receive recalled content; namespace policy is an application boundary; quarantine
can retain originals; encryption is external; logical deletion is not guaranteed
erasure. Explain retention, copied records, backups, and administrative access honestly.
Memory Guard is heuristic, not perfect DLP or prompt-injection prevention.

## Commands, links, and accessible formatting

- Preserve working commands and configuration spelling; do not rewrite syntax for tone.
- Verify examples against current parsers, defaults, and loader contracts.
- State prerequisites, target home, and whether a command previews or writes.
- Describe backup and rollback needs for persistence changes.
- Use relative local links, verify heading anchors, and label fenced code blocks.
- Give images useful alt text and keep essential instructions available as text.
- Preserve verified support links; never invent payment destinations.

## Release notes and third-party comparisons

Write release notes around user-visible changes, compatibility, migrations, and
material limitations. Preserve historical facts and attribution. Do not invent a
release, version, date, benchmark result, or deployment receipt for editorial work.
Avoid publishing private investigative details or internal assignment narratives.

Mann Memory has its own independent product identity. Preserve pinned comparative
research and capability audits, but keep detailed comparisons out of the introduction.
Use neutral language, name reference versions and methods, and distinguish comparison
from affiliation, API compatibility, or full parity. Claim equivalence only after
applicable behavior has been tested on both implementations.

## Publication checklist

Before publication, check grammar, punctuation, product naming, repetition, local
links, external destinations, commands, configuration examples, and feature claims.
Review the complete diff and scan the exact publication tree for secrets and unintended
personal references. Confirm that assets, behavior, identifiers, and unpublished
work remain intact.

Run `python scripts/check_docs.py` and applicable regression checks in disposable
HOME/HERMES_HOME/TMPDIR directories. Report actual results, untested boundaries,
and the verified remote commit. See [development](development.md) and
[CONTRIBUTING.md](../CONTRIBUTING.md).
