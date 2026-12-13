# Mann Memory brand guidelines

## Identity and attribution

**Mann Memory** is the official product name. **MannIndustries** develops and
maintains it. Use those spellings consistently in current-facing prose, package
descriptions, CLI help, artwork, and project profiles.

Mann Memory is an independent project for Hermes Agent, not an official Nous
Research product. Credit Hermes Agent and Nous Research, the Hermes community,
the existing Hermes Mann_Memory contributors, and SQLite where relevant. Preserve
all existing copyright, license, and upstream notices. Comparison with Honcho or
Plastic Labs does not imply affiliation, endorsement, shared code, or feature parity.

The public presentation does not rename technical compatibility identifiers:
`mann_memory`, `mann_memory_*`, `mann-memory`, `hermes-mann-memory`,
`LocalSQLiteMemoryProvider`, existing repository URLs, database paths,
configuration keys, or command names. Historical release names remain historical.
Branding alone must not change versions, dependencies, behavior, schema, settings,
services, or installed profiles.

## Positioning and voice

**Intelligent local-first memory for AI assistants.**

The personality is modern, intelligent, professional, approachable,
privacy-conscious, and dependable. Write clear, specific, welcoming English.
Explain what works, what is configurable, and what has not been verified.
Avoid hype, human-like consciousness claims, fear-based privacy marketing,
and claims of perfect understanding or security. Preserve the primary slogan
in the opening presentation and the secondary slogan in suitable closing material.

## Approved language

Primary slogan: **Intelligent memory. Meaningful continuity.**

Secondary slogan: **Remember. Understand. Evolve.**

Approved About description:

> Mann Memory: Intelligent local-first memory for Hermes Agent, featuring persistent knowledge, contextual retrieval, evidence-supported reasoning, automated memory consolidation, and configurable memory protection.

Use the slogans as positioning, not as a promise of general intelligence,
self-training, perfect recall, or guaranteed factual accuracy. The About description
summarizes the implemented capabilities with the following limits:

| Phrase | Implementation evidence | Required qualification |
| --- | --- | --- |
| Persistent knowledge | [SQLite engine](../mann_memory/_legacy.py), [database integrity tests](../tests/test_database_integrity.py), [storage guide](memory-management.md) | Stored records and derived claims are not independently verified knowledge. |
| Contextual retrieval | Provider prefetch, FTS5 search and context tools in the [engine](../mann_memory/_legacy.py) and [provider tests](../tests/test_mann_memory_provider.py) | Lexical retrieval and evidence assembly, not implemented semantic embeddings or a guarantee of complete recall. |
| Evidence-based reasoning | [Reasoning module](../mann_memory/reasoning.py), [evidence integrity tests](../tests/test_evidence_integrity.py), [reasoning guide](reasoning.md) | Deterministic conservative extraction, evidence inspection, and read-only context; not open-ended model reasoning or proof that a source is true. |
| Automated memory consolidation | Session-end hooks in the [provider](../mann_memory/provider.py), dream-cycle tests in the [provider suite](../tests/test_mann_memory_provider.py), [maintenance guide](maintenance.md) | Opportunistic, configurable deterministic processing; no independent scheduler, model training, or hidden cloud reasoning. |
| Configurable memory protection | Operator-bound policy in the [provider](../mann_memory/provider.py), [namespace tests](../tests/test_namespace_policy.py), [Memory Guard guide](memory-guard.md) | Namespace grants, read-only grants, review/quarantine, and capture controls; heuristic screening is not encryption or complete multi-tenant isolation. |

The [capability audit](intelligence-capability-audit.md) records demonstrated gaps
and distinguishes implemented functionality from proposed milestones. Do not
turn planned capabilities or a passing regression suite into verified parity claims.

## Privacy and public safety

Local-first describes local SQLite storage, not mandatory offline operation or an
end-to-end privacy guarantee. Retrieved content can enter Hermes prompts and reach
the configured model provider. Integrations, logs, exports, and backups have their
own policies. Mann Memory implements no encryption or guaranteed secure erasure;
quarantine can retain sensitive original text. See [privacy](../PRIVACY.md) and
[security](../SECURITY.md).

Use synthetic content in all examples and screenshots. Never publish credentials,
real memory databases, conversation transcripts, exports, profile details,
private hostnames, personal infrastructure, or confidential deployment information.

## Palette and typography

| Color | Value | Role |
| --- | --- | --- |
| Industrial Orange | `#E87924` | Primary accent and identity mark |
| Graphite | `#20252B` | Primary dark text and surfaces |
| Charcoal | `#12161C` | Dark-background foundation |
| Silver | `#A7B0BA` | Supporting text, lines, and secondary details |
| White | `#FFFFFF` | Light backgrounds and reversed text |

Use **DejaVu Sans**, falling back to a system sans-serif stack. Keep names legible
at small sizes; avoid decorative type, dense slogans in icons, and text baked into
screenshots where accessible text is possible. Do not assume every palette pairing
has sufficient contrast. Prefer graphite on white or white on deep charcoal for
body text; use orange as an accent rather than small body text on white.

## Asset library

Publish each named asset in **SVG and PNG**. SVG is the scalable source; PNG is the
raster fallback. Keep the same geometry, naming, colors, and aspect ratio across
formats. Use transparent backgrounds where the variant calls for them.

| Directory | Asset basenames |
| --- | --- |
| `branding/logos/` | `primary-logo`, `horizontal-wordmark`, `vertical-wordmark`, `logo-transparent`, `logo-light`, `logo-dark`, `logo-monochrome-black`, `logo-monochrome-white` |
| `branding/icons/` | `product-icon`, `product-avatar` |
| `branding/banners/` | `readme-banner-light`, `readme-banner-dark`, `social-preview` |
| `branding/corporate/` | MannIndustries presentation material, clearly distinct from the product identity |

Choose the light composition for light surfaces and the dark composition for dark
surfaces. Use the monochrome black/white versions when color reproduction is not
available; never fake a monochrome variant by reducing opacity. Keep icons square
and allow for circular avatar cropping. Keep banner text inside a generous safe
area so previews do not crop the identity or slogan.

Reserve clear space of at least one node diameter around the standalone symbol
and one capital-M height around complete wordmarks. Use the standalone icon below
240 px lockup width; show it at 24 px or larger. Never shrink slogans below legible
body-text size. Use the square avatar, not a cropped horizontal wordmark, for
circular presentations. Preview approved assets in the [asset gallery](../branding/README.md).

Preserve proportions and clear space; never stretch, skew, add effects, recolor
arbitrarily, or combine the mark with upstream logos in a way that suggests official
endorsement. Provide meaningful alt text such as “Mann Memory — Intelligent memory.
Meaningful continuity.” Use the product name as text alongside small icons. Do not
invent trademark registration, certification, or artwork license terms.

## Review checklist

- Product spelling, MannIndustries credit, slogans, and palette are consistent.
- Existing upstream credit, copyright, MIT license, and technical names remain intact.
- Capability language includes the relevant reasoning, automation, and privacy limits.
- Assets render on light/dark surfaces and remain readable at their intended size.
- SVG and PNG counterparts exist, and documentation links resolve.
- Changes are presentation-only and contain no private data.

Follow the [documentation style guide](documentation-style-guide.md) and
[contribution guide](../CONTRIBUTING.md) when updating public material.
