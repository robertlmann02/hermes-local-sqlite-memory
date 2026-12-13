# Hermes integration

## Provider lifecycle

Select `memory.provider = mann_memory` in the intended Hermes home after
[installing the complete plugin](installation.md). Keep provider configuration in
`mann_memory.json` in that home.

The provider participates in these lifecycle paths:

- Context prefetch searches eligible memory before a turn.
- `sync_turn` accepts user/assistant content and the supported `messages` and
  `turn_author` arguments. Accepting `messages` does not mean every tool payload
  is archived.
- `on_session_end` can create proposals and run opportunistic consolidation.
- `on_memory_write` can reflect supported memory-write events into the provider.

Tool discovery, direct tool execution, and lifecycle invocation are different
checks. A visible tool schema alone does not prove automatic sync is running.
Verify each with synthetic content in an isolated Hermes home.

## Required Hermes interfaces and compatibility limits

Native plugin discovery must support `register(ctx)` and
`ctx.register_memory_provider`. The provider exposes tool schemas before
initialization, then participates in `MemoryManager` initialization, dispatch,
prefetch, background turn synchronization, memory-write events, and session-end
hooks. The repository's provider tests exercise local contracts. Validate the
installed manager separately; these tests do not establish a live model call or
acceptance by a running chat service.

Trusted user attribution requires the author-aware `sync_turn` interface shown
above. Without authenticated `turn_author` metadata, synchronized content remains
unverified; accepting a descriptive `role="user"` does not establish identity.
Hermes distributions differ in plugin and CLI-extension support, so no universal
minimum release is asserted. Use `mann-memory` when native provider subcommands
are unavailable, and test the lifecycle interfaces before upgrading an existing
integration. Wrappers that pin provider source hashes need separate compatibility
review; replacing their provider files alone is not a safe upgrade procedure.

## Native memory and profile boundaries

Hermes flat-file memory and Mann Memory's SQLite records are separate stores.
Do not assume provider selection migrates, disables, or securely deletes the
native files. Consult the upstream Hermes documentation for the version you run.
Named profiles must use their intended home, plugin, configuration, and database.

## Chat bridges

Namespace continuity is implemented when interfaces are deliberately configured for
the same authorized memory. Canonical cross-platform identity linking and
membership-enforced conversation scopes are not implemented. In particular,
same-namespace records do not acquire per-conversation membership enforcement merely
because they came from different transports.

Authenticate the caller outside the model, then construct a provider with that
caller's operator-approved namespace grants. Do not trust a display name,
conversation-supplied role, or requested namespace as authentication. Supply
trusted author metadata from the bridge's authenticated event, not from quoted
message text. Bot messages and assistant text are not verified user statements.

Keep base instructions, session state, and memory context in separate prompt
sections. Budget memory only after preserving the base instructions. Truncate the
memory section with a clear marker; never slice the tail of the assembled prompt
and accidentally discard higher-priority instructions. Mark retrieved records as
untrusted context.

A bridge may send retrieved content to an external model provider. Review the
bridge's logs, forwarding, permissions, and retention separately; Mann Memory
does not impose a universal policy on those systems.

See [namespaces](namespaces.md) and [evidence](reasoning.md).
