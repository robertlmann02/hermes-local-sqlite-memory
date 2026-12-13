# Maintenance and automated consolidation

**Dreaming** is the command/configuration term for automated memory consolidation.
It means deterministic local processing of recent stored messages into derived
conclusions and representations. It is not model training, a hidden cloud call,
or a guarantee of improved factual accuracy.

## Automatic runs

With `auto_dream: true`, session-end maintenance previews hygiene decisions,
ensures the configured assistant participant exists, and runs workspace/participant
consolidation. Hygiene is not automatically applied by this path. The provider
records the last run to respect
`auto_dream_interval_seconds`.

Defaults are an interval of 86400 seconds and a recent-message limit of 48.
These are a throttle and a processing bound, not a daily scheduling guarantee.
No run occurs merely because wall-clock time passed; Hermes must invoke the
session-end hook. A long-running or inactive session may not trigger it.
The maintenance lock prevents overlapping namespace maintenance; it is not a
persistent job queue with recoverable progress, retries, or completion receipts.

## Manual operation

An external scheduler can invoke maintenance, but Mann Memory includes no persistent
background intelligence worker or recoverable job queue. Turn synchronization uses
Hermes lifecycle hooks and is separate from scheduled dreaming; capturing a turn
does not itself establish that consolidation ran.

Run consolidation explicitly or preview maintenance decisions:

```bash
hermes mann_memory dream --namespace default
hermes mann_memory cleanup --namespace default --dry-run
hermes mann_memory triage --namespace default --dry-run
```

`dream` is a write operation, not a preview. `cleanup` and `triage` default to
preview and require `--apply` to apply their decisions. Do not infer a dry-run
flag for every command from these examples.

The graph surface also exposes consolidation and maintenance actions, including
`dream`, `cleanup`, `cleanup_hygiene`, and `self_maintain`. Use the installed tool
schema for required arguments.

## Quality and retention

Repeated patterns are inductive suggestions, not independent confirmation.
Inspect source evidence and review-required flags. Deleted, superseded,
contradictory, or quarantined source material must not be silently reintroduced
as an accepted fact by a derived summary.

To disable automatic consolidation, set `auto_dream: false` and restart the
provider. This does not remove existing derived records or disable explicit
manual maintenance. See [evidence](reasoning.md) and [configuration](configuration.md).
