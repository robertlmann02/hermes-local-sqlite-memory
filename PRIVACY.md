# Privacy

Mann Memory stores data locally in SQLite. It does not require a hosted memory
service, vector database, embedding provider, or cloud account. Local storage is
not a promise that all assistant processing stays on the device.

The provider's retrieval and consolidation are deterministic local operations;
they do not invoke a model or embedding service. This does not restrict what an
integrating application does with retrieved content.

## Information stored

Explicit tools and enabled Hermes hooks can retain memories, conversation
excerpts, participant/session identifiers, proposals, evidence quotes,
conclusions, derived representations, and guard metadata. Turn synchronization,
automatic proposals, and automatic consolidation are enabled by default; see
[configuration](docs/configuration.md) to change those paths.

## Information leaving the device

Retrieved memory can enter Hermes prompts and be transmitted to the configured
model provider. A chat bridge, Hermes runtime, logging system, or backup service
can make additional copies under its own policy. Review each integration rather
than treating the provider's local database as an end-to-end privacy guarantee.

## Protection and retention

Mann Memory does not implement encryption. Protect database files, SQLite
sidecars, logs, exports, and backups with restricted permissions and appropriate
encrypted storage. Quarantine may contain original sensitive text; it is not a
secret vault or a redaction mechanism.

Archive/delete changes logical status and normal recall eligibility. It does not
guarantee physical erasure from SQLite pages, WAL, derived records, filesystem
snapshots, or old backups. Retention and disposal of those copies remain operator
responsibilities. Namespaces are application boundaries, not filesystem isolation.

Do not commit or publicly upload live databases, exports, logs, profile files,
private conversation content, or credentials. Use synthetic examples for support.
See the [data-handling checklist](docs/privacy.md) and [SECURITY.md](SECURITY.md).
