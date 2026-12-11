# Namespaces and access policy

## Ordinary access

A provider binds to an operator-selected `namespace`. Ordinary access defaults to
that namespace only. `allowed_namespaces` grants a finite additional set; the
bound namespace remains included. Passing a namespace argument selects within
those grants, not beyond them. Omitting `--namespace` uses the configured bound
namespace; an explicitly empty or invalid value is rejected.

New canonical identifiers use 1–64 ASCII characters: the first is a letter or
digit; subsequent characters may also be `_`, `.`, or `-`. Identifiers are
case-sensitive. Invalid explicit identifiers fail rather than being silently
lowercased, truncated, replaced, or redirected to `default`.

ID-addressed operations must authorize the actual record namespace. Supplying an
authorized namespace next to a foreign record ID does not authorize that record.
The same rule applies to evidence, participants, sessions, and supersession links.

## Read-only fact sharing

`read_only_namespaces` adds operator-approved durable-fact read grants. It does
not grant writes, raw conversation access, portability, or derived raw conversation
context from those namespaces. To allow writes, remove the namespace from the
read-only list and grant ordinary access explicitly. Administrator mode is a
distinct trusted scope.

## Legacy aliases

Older versions normalized identifiers. Before upgrading, inventory existing
canonical names and backups. Where compatibility requires it, configure an
explicit `namespace_aliases` mapping from the old requested name to the existing
stored identifier. This is an operator decision, not an automatic namespace merge
or data migration. Avoid ambiguous aliases that collapse distinct callers.

## Administrator access

`access_mode: administrator` is an explicit trusted configuration grant for
operator administration. Do not expose it as a model-visible escalation flag or
accept it from request metadata. Use ordinary grants for everyday assistants.

The standalone CLI and direct library storage are trusted operator surfaces.
Review their scope before using them on a shared database. A physical database
backup can contain every namespace, even when an operator is interested in only
one. Ordinary transfers must use authorized scoped data; see [backup](backup-and-recovery.md).

## Deployment boundary

Namespaces are not operating-system users, encryption keys, or a complete
multi-tenant security system. A process with direct file access can bypass the
provider. For stronger separation, use separate data files and restricted
operating-system identities or other deployment isolation appropriate to the
threat model.
