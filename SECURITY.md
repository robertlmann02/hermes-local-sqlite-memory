# Security policy

## Scope and reporting

GitHub private vulnerability reporting is enabled for this repository. Use
[Report a vulnerability](https://github.com/robertlmann02/hermes-local-sqlite-memory/security/advisories/new)
to submit a private report. Do not post secrets, live databases, or exploit
details against a private deployment in a public issue. No security-reporting
email or response-time commitment is published here.

Provide the affected revision, a minimal synthetic reproducer, impact, required
privileges, and any suggested mitigation through private vulnerability reporting.
Security fixes target the maintained code; this document does not promise support
for every historical release.

## Security model

Ordinary provider access is bound to operator-controlled namespace grants.
Tool arguments, role text, certainty labels, and supplied record IDs cannot grant
administrator authority. ID-addressed access and graph relationships require
ownership checks. Possible-secret quarantine is administrator-only and excluded
from normal recall.

The trusted operator CLI, direct library access, arbitrary Python/SQL, and
processes that can read the database are outside the ordinary application
boundary. Namespace policy is not an operating-system sandbox or a complete
multi-tenant isolation mechanism.

Memory Guard is deterministic heuristic screening, not complete prompt-injection
prevention, secret redaction, or a factual verifier. Retrieved content remains untrusted.
Checksums detect artifact changes relative to a manifest; they do not authenticate
an export's author. Mann Memory implements no encryption or guaranteed secure
erasure.

## Operator precautions

Restrict database and transfer-file access, minimize administrator grants, keep
backups protected, and separate callers at the operating-system level when
required. Rotate exposed credentials even if their memory rows are removed.
Never run an untrusted plugin under an identity that can read sensitive data.

See [PRIVACY.md](PRIVACY.md), [namespaces](docs/namespaces.md), and
[Memory Guard](docs/memory-guard.md).
