# Configuration

The provider reads `$HERMES_HOME/mann_memory.json`. Values passed by the trusted
embedding application override file values. The effective Hermes home is selected
by the runtime; verify it before changing configuration. Restart the affected
provider process after changes.

## Storage and lifecycle settings

| Key | Default | Meaning |
| --- | --- | --- |
| `db_path` | `$HERMES_HOME/mann-memory/memory.sqlite3` | Local SQLite file; the Hermes-home placeholder is expanded |
| `namespace` | `default` | Bound namespace |
| `context_limit` | `8` | Prefetch result limit, clamped to 1–20 |
| `sync_turns` | `true` | Persist synchronized turn excerpts and graph messages |
| `auto_propose` | `true` | Create review proposals at session end |
| `auto_dream` | `true` | Run opportunistic consolidation at session end |
| `auto_dream_interval_seconds` | `86400` | Minimum interval between automatic runs; not a scheduler |
| `auto_dream_limit` | `48` | Recent messages inspected; clamped to 1–100 |
| `assistant_handle` | `default` | Assistant participant handle for consolidation |

## Access settings

| Key | Default | Meaning |
| --- | --- | --- |
| `access_mode` | `namespace` | Ordinary scoped access; `administrator` is an explicit trusted operator grant |
| `allowed_namespaces` | Bound namespace only | Finite additional namespace grants |
| `read_only_namespaces` | Empty list | Additional durable-fact read grants; no writes, raw conversations, or portability |
| `namespace_aliases` | Empty mapping | Explicit legacy identifier mappings; not automatic normalization |
| `portability_root` | `$HERMES_HOME/mann-memory/transfers` | Allowed root for ordinary file transfers |

Read-only grants share eligible durable facts without granting access to raw
conversation records, derived raw conversation context, mutations, or file
transfers. Do not use them to share an entire conversation archive.

These are operator policy, not model-visible escalation arguments. Do not accept
configuration updates from tool-call metadata or conversation text.

A conservative setup that disables automatic content capture and consolidation:

```json
{
  "namespace": "default",
  "access_mode": "namespace",
  "sync_turns": false,
  "auto_propose": false,
  "auto_dream": false
}
```

Disabling these hooks does not disable explicit memory tools, delete existing
records, or disable native Hermes flat-file memory. Treat each store and each
write path separately.

Use [namespaces](namespaces.md) before adding grants or aliases, and
[data handling](privacy.md) before selecting capture defaults for shared chats.
