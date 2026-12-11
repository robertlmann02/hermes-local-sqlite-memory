# Review workflow

## Proposal lifecycle

Review proposals record candidates separately from active durable memory.
Pending, approved, rejected, and quarantined are different states. Approval is a
write decision, not proof that a claim is correct. Suspicious content remains
subject to guard checks at persistence boundaries.

```bash
hermes mann_memory review list --namespace default
hermes mann_memory triage --namespace default --dry-run
hermes mann_memory cleanup --namespace default --dry-run
```

Inspect source attribution, evidence, relevance, duplication, and sensitivity
before approval. A high confidence number, a role label, or wording that resembles
a personal fact does not independently qualify a proposal for promotion.

## Triage versus cleanup

Triage previews proposed decisions and can apply eligible promotions. It keeps
other candidates for review rather than rejecting them automatically. Automatic
promotion requires verified matching evidence, explicit certainty, confidence of
at least 0.65, and no review-required flag; labels alone are insufficient.
Inductive and abductive claims remain review-required rather than being treated
as verified user facts.

Manual approval also requires eligible verified supporting evidence and explicit
or deductive certainty. Approval can fail even when an operator has permission
to inspect the proposal; inspection authority does not establish evidence.

Cleanup hygiene is narrower: it rejects obvious duplicate/noisy proposals and
archives duplicate active memories. It does not auto-approve proposals or
hard-delete durable memories. Both CLI workflows default to preview; `--apply`
changes data. Read each result, including skipped or retained items.

## Correcting durable memory

The `memories` command group lists, shows, updates, archives, and logically deletes
records by ID. Copy IDs from actual output; placeholder IDs are not commands.
After a correction, search again and inspect linked conclusions and
representations for stale claims. Archive/delete excludes the durable record from
normal recall but does not guarantee physical erasure or removal from backups.

Ordinary review is namespace-scoped. Possible-secret quarantine requires an
administrator; it is not a normal pending-review queue. See
[Memory Guard](memory-guard.md) and [CLI reference](cli.md).
