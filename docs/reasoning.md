# Reasoning and evidence

Mann Memory distinguishes stored content, source attribution, and derived claims.
An evidence link makes a claim inspectable; it does not make the claim true.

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
learned user models or observer-specific perspectives. The current provider has
no directional observer/observed memory model. See the
[capability audit](intelligence-capability-audit.md) for detailed comparisons and gaps.

When correcting or retiring a claim, inspect its supporting and derived records.
A stale representation must not be treated as new evidence for a retired source.
Review [retention](memory-management.md#recall-eligibility-and-retention) and
[consolidation](maintenance.md) together.
