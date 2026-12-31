# Reasoning and evidence

Mann Memory distinguishes stored content, source attribution, and derived claims.
An evidence link makes a claim inspectable; it does not make the claim true.

## Conversation identity and retirement

Synchronization commits the turn, nonblank messages and search rows together.
Replay detection matches the current transcript entry. It prefers a stable
`platform_message_id`, then `message_uid`, then `id`, `message_id` or `event_id`.
The key includes the platform, session and speaker within the namespace.
Without an ID, identical words can represent separate events. Version 1.1.1
did not record the platform in the fallback key. A unique local receipt with
matching provenance and content can bind to the first matching platform on
replay. The original platform cannot be reconstructed from that receipt alone.
Keep session IDs distinct when migrating multiple platforms.
Extraction filters the session and participant before taking the recent window.
It groups observations by authenticated speaker, not by display name or wording.
This does not identify an anonymous speaker or provide per-user access controls
within a shared workspace.

In multi-speaker context, supported personal facts carry speaker labels.
Unresolved personal claims can be omitted, and read-only fact sharing does
not grant speaker lookup. A conclusion and its approved memory remain
separate evidence records but count once in the summary for that speaker.
Legacy native mirrors that cannot be matched exactly after a removal stay
inspectable with `mirror_pending` and are withheld from automatic prefetch.
Review the original entry before archiving a stale copy by ID.

The first open creates a derived retirement index and populates it from existing
history. Subsequent lookups check indexed keys rather than a fixed retirement
window. If the index schema is incomplete, recall pauses. Inspect a backup and
rehearse reopening a copy before repair. Do not delete archived rows. New
messages link to turns by ID; older copies use conservative same-session, role
and text matching, which may hide identical repeats. Forgetting suppresses recall,
not physical storage or existing backup copies.

## Conclusion metadata

Conclusions can include premise references, quoted evidence, a support summary,
caveats, supersession, an extraction method, and a review-required flag. Certainty
labels are `unspecified`, `explicit`, `deductive`, `inductive`, and `abductive`.
These describe the recorded reasoning category, not independently verified truth.
Confidence is supplied/scored metadata, not a calibrated probability.

Evidence can point to supported memory, proposal, participant, session, message,
turn, conclusion, and representation records. A useful reference must resolve to
an authorized, eligible source; a quote must agree with the source. A matching
quote still does not establish whether the source statement was accurate.

## Attribution

Only trusted runtime lifecycle context can establish verified user provenance.
Text such as `user:`, a role field submitted by a tool, an author name in a claim,
or an imported `verified_user` flag cannot establish that trust. Historical rows
without trusted provenance remain historical, unverified data.

Imports may preserve evidence relationships, but cannot manufacture authenticated
origin. Review authenticity and relevance before relying on imported conclusions.

## Extraction and context

Retrieval currently uses SQLite FTS5 lexical search with BM25 ranking and prefix
matching. Automatic prefetch retrieves eligible durable memories; on-demand context
can also include synchronized turns, messages, and evidence-linked conclusions.

| Implemented capability | Current scope |
| --- | --- |
| Evidence-supported knowledge extraction | Conservative templates recognize selected explicit statements from authenticated user messages; session-end review proposals are a separate heuristic workflow. |
| Deductive reasoning | A narrow, single-message `If A, then B. A.` form produces a review-required conclusion. |
| Inductive suggestions | Dreaming can suggest recurring keyword patterns for review; repetition is not independent corroboration. |
| Contradiction handling | Explicit conflict and supersession links plus narrow identity-slot comparisons help identify some inconsistent claims. |
| Evidence-linked conclusions | Source eligibility, namespace, quotes, dependencies, and retirement are checked when validating evidence. |
| Temporal organization | Timestamps and recency ordering organize records; general temporal reasoning is not implemented. |

Semantic embeddings, hybrid lexical/vector retrieval, configurable model reasoning
depth, and general-purpose model-assisted inference are not implemented. The
[capability audit](intelligence-capability-audit.md) retains negative test results
and proposed engineering acceptance criteria; they are not passing capabilities.

```bash
hermes mann_memory extract --namespace default --dry-run
hermes mann_memory reason "documentation requirements" --namespace default
```

Extraction is deterministic and conservative, not open-ended model reasoning.
It recognizes a limited set of complete-message templates, including a narrow
single-message conditional deduction. Induction produces keyword-based pattern
suggestions, not general multi-source inference. Preview proposed conclusions
before writing. Read-only reason context assembles
ranked claims, supporting records, and caveats without making those claims an
authoritative answer. Inductive patterns require review; repeated text is not
independent corroboration.

Peer representations are filtered bullet lists of accepted conclusions, not
learned user models, detailed assistant capability models, or observer-specific
perspectives. The current provider has no directional observer/observed memory
model. See the
[capability audit](intelligence-capability-audit.md) for detailed comparisons and gaps.

When correcting or retiring a claim, inspect its supporting and derived records.
A stale representation must not be treated as new evidence for a retired source.
Review [retention](memory-management.md#recall-eligibility-and-retention) and
[consolidation](maintenance.md) together.
