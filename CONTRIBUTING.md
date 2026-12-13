# Contributing

Mann Memory is developed and maintained by MannIndustries with credit to the
Hermes Mann_Memory contributors, Hermes Agent and Nous Research, the Hermes
community, and SQLite. It is an independent project, not an official Nous Research
product. Contributions should preserve the public provider
identifier `mann_memory`, the `hermes-mann-memory` distribution identity, existing
attribution, and the MIT license unless an intentional change is agreed.

Use the [brand guidelines](docs/BRAND_GUIDELINES.md) for current-facing product
presentation and the [documentation style guide](docs/documentation-style-guide.md)
for public prose and examples. Branding changes are presentation-only: do not
rename compatibility identifiers or change runtime behavior, schema, settings,
services, or existing profiles as part of a visual refresh.

## Before proposing a change

Check existing issues and describe the user-visible problem, expected behavior,
and compatibility impact. Use [SECURITY.md](SECURITY.md) for vulnerabilities, not
a public exploit report. Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

Keep changes focused. Pair behavior changes with synthetic regression tests and
updates to the relevant guide. Do not claim deployment compatibility, isolation,
performance, or security properties without exercised evidence.

## Development

See [development](docs/development.md) for source layout, local commands, and the
security review checklist. Use Python 3.11+ with SQLite FTS5, an isolated virtual
environment, and a compatible Hermes runtime/source for integration tests.

Tests must use disposable homes and synthetic data, with no live memory
profiles, production credentials, provider-network requests, or gateway startup.
Never add a real database, export, private hostname, private namespace, or
conversation transcript to a fixture or screenshot.

## Submitting a change

Explain what changed, why, tests actually executed, and any remaining limitations.
Distinguish a passing unit test from a real integration check. Include migration,
backup, and rollback implications when touching persistence. Preserve historical
changelog facts and dates; record new work separately rather than rewriting a
past release as though it had today's behavior.

Run the relevant tests and documentation checks before review. Do not suppress a
security regression simply to make an older insecure assertion pass. Maintainers
may request a smaller patch, more evidence, or a different compatibility approach.
