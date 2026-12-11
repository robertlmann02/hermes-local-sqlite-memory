# CLI and tools

## Entry points

`mann-memory` is the standalone trusted operator CLI installed by the Python
package. Select the target explicitly; global options precede the command:

```bash
mann-memory --home /path/to/hermes-home status
mann-memory --home /path/to/hermes-home search "documentation" --namespace default
```

`--database PATH` overrides the database path. `--admin` is an explicit operator
administrator grant, not a runtime tool argument; use it only when the operation
needs that scope. Without it, use the configured namespace grants.

`hermes mann_memory` is the native provider command on Hermes versions
that register the extension. Use `--help` to inspect the installed interface;
Hermes runtime versions differ in extension discovery.

The operator CLI is not an untrusted caller boundary. Do not expose it unchanged
as a public chat endpoint or assume its scope equals an ordinary provider grant.

## Command groups

| Command | Purpose |
| --- | --- |
| `status` | Inspect provider/database status |
| `remember`, `search` | Write a durable candidate and retrieve eligible content |
| `review` | List, propose, approve, or reject candidates |
| `memories` | List, show, update, archive, or logically delete durable records |
| `forget` | Archive or logically delete a durable record |
| `conclusion` | Write a conclusion with reasoning/evidence metadata |
| `extract` | Deterministic conclusion extraction; use `--dry-run` to preview |
| `reason` | Read-only evidence context |
| `dream` | Run local consolidation; writes derived records |
| `triage` | Preview review decisions; `--apply` changes data |
| `cleanup` | Preview hygiene decisions; `--apply` changes data |
| `portability` | Export/import, snapshots, bundles, restore, migration history |

Examples using the native form:

```bash
hermes mann_memory memories list --namespace default --status active
hermes mann_memory review list --namespace default
hermes mann_memory extract --namespace default --dry-run
hermes mann_memory triage --namespace default --dry-run
hermes mann_memory portability migrations
```

Use returned record IDs for ID-addressed operations. Omitting `--namespace`
uses the bound namespace from configuration; an explicitly empty or invalid
value is rejected. `--namespace` is not an access grant. Verify the selected home/database before mutations. Do not put
credentials or private conversation text in shell arguments.

## Runtime tool identifiers

| Tool | Responsibility |
| --- | --- |
| `mann_memory_store` | Durable write path |
| `mann_memory_search` | Search eligible memory/turn content |
| `mann_memory_context` | Assemble context |
| `mann_memory_review` | Proposal workflow |
| `mann_memory_forget` | Retire durable memory |
| `mann_memory_manage` | ID-addressed inspection and correction |
| `mann_memory_graph` | Graph records, reasoning, extraction, and maintenance |
| `mann_memory_portability` | Authorized data transfer and recovery |
| `mann_memory_status` | Scoped status |

Use the installed schemas for graph action arguments. Runtime schemas do not
offer an administrator escalation argument. See [namespaces](namespaces.md),
[review](review.md), and [backup](backup-and-recovery.md).
