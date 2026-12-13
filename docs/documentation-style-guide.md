# Documentation style guide

## Names and voice

Use **Mann Memory** for the product and **MannIndustries** for its developer and
maintainer. Follow the [brand guidelines](BRAND_GUIDELINES.md) for slogans,
approved positioning, artwork, palette, and attribution. Preserve technical
identifiers, command spelling, repository URLs, upstream credit, and historical
release names exactly.

Write concise, task-focused English with sentence-case headings. Explain what an
operator needs to know before an action, then give a minimal reproducible example.
Avoid superlatives, untested compatibility claims, and repeated marketing text in
technical guides.

## Evidence and limitations

Describe implemented behavior separately from plans. Ground feature claims in
source or synthetic tests; distinguish source inspection, unit regression,
native integration, and live deployment verification. Never present historical
test counts or benchmark timings as current results.

“Local-first” means local storage, not mandatory offline operation. Mention that
retrieved memory can reach the configured model provider where relevant. Do not
claim encryption, secure erasure, perfect prompt-injection defense, complete
isolation, calibrated confidence, or model-based reasoning that is not implemented.
Evidence references make a claim inspectable, not necessarily true.

## Examples and formatting

- Use relative Markdown links for local guides and source; verify heading anchors.
- Use fenced code blocks with language labels and backticks for literal identifiers.
- Use synthetic records and generic paths such as `/path/to/hermes-home`.
- State whether commands preview or write, and list required grants or prerequisites.
- Include backup and rollback considerations for persistence changes.
- Never include real credentials, databases, exports, transcripts, profiles, private
  hostnames, or personal infrastructure in documentation, screenshots, or fixtures.
- Give images meaningful alt text; keep essential instructions available as text.

## Checks

Run `python scripts/check_docs.py` after Markdown changes. For changes to examples,
CLI help, manifests, or package descriptions, run the relevant regression tests
in disposable HOME/HERMES_HOME/TMPDIR directories. Report the commands actually
executed, their outcomes, and any untested limitations. See [development](development.md).
