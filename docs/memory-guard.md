# Memory Guard

Memory Guard is a deterministic local screening layer for content entering
memory. It uses patterns and scores, not a model-based safety guarantee.

## What it checks

Patterns include attempted instruction overrides, possible credentials or
private-key material, identity/namespace contamination, and text written as
higher-priority system instructions. Checks apply to persistence paths rather
than treating a benign-looking tool name as sufficient assurance.

A suspicious candidate may enter the review queue as `quarantined` instead of
becoming active memory. Normal recall excludes quarantined content. The default
review list shows pending proposals, not the quarantine backlog.

## Sensitive quarantine

Possible-secret entries are administrator-only. Use a trusted operator surface
for inspection; do not broaden an assistant's grants just to view a blocked
candidate. Quarantine can retain the original text and guard reasons. It is not
redaction, encryption, a vault, or proof that a credential was never exposed.

If a real credential entered memory, follow the credential owner's revocation
and rotation process. Then review database rows, logs, exports, and backups for
copies. Do not paste the credential into a public issue or a model prompt to ask
whether it looks sensitive.

## Limits

False positives and false negatives are possible. A guard score cannot establish
truth, ownership, intent, or authorization. Even allowed records remain untrusted
data. Keep retrieved text below system/operator instructions and retain normal
application permission checks. Administrator access is not a safe way to bypass
those checks in an ordinary model-visible tool call.

See [SECURITY.md](../SECURITY.md), [review workflow](review.md), and
[data handling](privacy.md).
