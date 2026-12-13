# Intelligent memory capability audit

Hermes Local Mann Memory is an independent Mann Industries memory provider. It is not affiliated with Honcho, Plastic Labs, or Nous Research. Functional comparison does not imply API compatibility or a shared implementation.

## Scope and reference versions

This is the original, preimplementation Milestone 1 matrix, audited on December 12, 2026. It is also the updated matrix for this audit-only increment: no provider implementation, schema, runtime configuration, production database, or service was changed. Milestones 2–10 remain incomplete. This report does not advertise complete Honcho parity.

| Component | Pinned reference |
|---|---|
| Hermes Local Mann Memory baseline | `0ead8e9b0294b6b64b3b59b9c9617ab52355178e`, package 1.1.0 |
| Honcho source | `0be37c2f0b4c4b1b9ee331914259e1ef90ef11c4`, server 3.8.0 |
| Honcho SDKs | Python and TypeScript 2.11.0, in that source snapshot |
| Honcho CLI | 0.7.0, in that source snapshot |
| Honcho Hermes plugin at reference main | 1.3.1, in that source snapshot |
| Hermes upstream | `e714cceb10b0c9844683678b95cf225aca399914` |
| Hermes catalog-selected Honcho | `b36280b3f83aa12b53b81b04dd66c95a4e7a2143`, plugin 1.3.0, not reference main |
| Public Talk integration reviewed | `b016905a18ae631906f0d4472a8f671f7a0da012` |

References are source snapshots, not a promise that a moving branch remains at those versions. The [reference audit](honcho-reference-audit.md) traces Honcho architecture, reasoning, SDK, API, CLI, deletion, and native provider behavior. The authoritative [Hermes provider guide](https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin) was also inspected.

Method: source and test review, isolated execution of Mann's full published baseline suite, and new synthetic capability probes using the assembled public store/provider. Honcho service/model execution was not performed. No Honcho-generated answers were fabricated or substituted. Therefore no row is classified “Equivalent and verified”: that requires a two-engine behavioral comparison, not similar names or passing Mann tests alone.

Classification vocabulary:

- Equivalent and verified: equivalent acceptance behavior executed on both pinned implementations.
- Implemented differently: applicable purpose exists through a different mechanism, without asserting identical coverage.
- Partially implemented: real implementation supplies a limited subset or has a demonstrated gap.
- Missing: no applicable implementation found in Hermes Local Mann Memory.
- Requires optional dependencies: an implemented optional integration requires extra components; an imagined future dependency does not qualify.
- Not applicable to Hermes Local Mann Memory: reference deployment/hosting details deliberately excluded from the local-first design.

Source references below are relative to the Mann baseline unless prefixed `H:` for the pinned Honcho repository. Test references describe coverage; executed results are listed separately. Existing capability names do not establish intelligence equivalence.

## Original and updated capability matrix

| Capability | Classification | Mann implementation and limitation | Evidence / required verification |
|---|---|---|---|
| Local durable memory | Implemented differently | SQLite, logical statuses, provenance, types, importance and confidence; not PostgreSQL documents | `_legacy.py:830–932`; database/CRUD suites |
| Independent workspaces | Partially implemented | Workspace is keyed by namespace; namespace grants work, but no independent workspace memberships or hierarchy | `_legacy.py:487–493`; `permissions.py:18–81` |
| Stable peer primitives | Partially implemented | Namespace-local handle and opaque ID; no issuer-qualified canonical actor identity | `_legacy.py:1017–1039`; subject-distinction probe fails |
| Human/assistant/external peers | Partially implemented | Descriptive roles exist; role does not authenticate ownership or define visibility | `provider.py:113–121`; `security.py:156–166` |
| Sessions | Partially implemented | Namespace-qualified session IDs and metadata; no complete lineage/reset/rewind contract | `security.py:261–284`; namespace tests |
| Session membership | Missing | No temporal membership table or membership-based retrieval authorization | `_legacy.py:494–563`; H: `src/models.py:139–217` |
| Message attribution | Partially implemented | Runtime author provenance, separate user/assistant messages; depends on authenticated caller | `provider.py:108–123`; assistant-as-user probe passes |
| Conversation scope enforcement | Missing | Stored scope labels do not enforce same-namespace peer/session visibility | `reasoning.py:426–457`; `permissions.py:154–177` |
| Project contexts | Partially implemented | Project type/namespace conventions exist; no authorized project membership or scope projection | `_legacy.py` memory types and context; H: scope projection |
| Cross-session continuity | Partially implemented | Namespace-level recall works; authorized viewer-aware continuity is not implemented | cross-session probe passes only namespace continuity |
| Canonical cross-platform person | Missing | No explicit account-to-person link registry, split/revoke workflow, or issuer-qualified uniqueness | `provider.py:115–121`; no name-based automatic merging should be introduced |
| Profile/workspace/account separation | Partially implemented | Profile binding and immutable namespace grants exist; actor and conversation authorization are external | `provider.py:51–77`; `permissions.py` |
| Directional observation | Missing | No observer→observed model or witnessed-session visibility windows | `reasoning.py:486–510`; H: observer/observed collections |
| Observation modes | Missing | No observe-user/assistant/both/directional policy; author validation is not such a policy | `provider.py:108–121` |
| Peer cards | Partially implemented | Evidence-filtered bullet representation; no separate structured durable card and detailed model | `reasoning.py:486–510` |
| Evolving detailed representations | Partially implemented | Recent accepted conclusion selection; no learned narrative/user model | `reasoning.py:486–510`; representation tests |
| Explicit fact derivation | Partially implemented | Conservative complete-message templates, authenticated users only; not general-language extraction | `reasoning.py:57–83,459–484`; explicit probe passes |
| Preferences and communication style | Partially implemented | Narrow first-person preference/use forms; no comprehensive preference taxonomy | evidence tests; narrow explicit probe only |
| Goals/projects/relationships/experience | Partially implemented | Manual types and some remember/possessive forms; no comprehensive extraction | `_legacy.py:212–288`; general extraction untested |
| Hypothetical/quoted/temporary distinctions | Implemented differently | Conservative deterministic exclusions; deliberately sacrifices recall | `reasoning.py:57–83`; evidence ambiguity tests |
| Model-assisted derivation | Missing | No model client, structured model result validation, or privacy authorization | no model execution path in selected store/provider |
| Deductive reasoning | Partially implemented | Single-message `If A, then B. A.` form; no general multi-premise or cross-session inference | evidence narrow-deduction test; `reasoning.py:74–80` |
| Inductive reasoning | Partially implemented | Review-required keyword pattern suggestion; not model-assisted inference from independent evidence | `reasoning.py:512–544`; no calibrated confidence claim |
| Contradiction analysis | Partially implemented | Explicit links and narrow identity-slot comparison; not semantic/subject-aware conflict resolution | `reasoning.py:256–315`; evidence conflict tests |
| Dialectic natural-language answers | Missing | `reason_context` assembles evidence; it does not synthesize a model-reasoned answer | `reasoning.py:426–451`; no keyword/LLM equivalence claim |
| Configurable reasoning depth | Missing | No minimal/low/medium/high/max model budgets or multi-pass reasoning loop | H: `src/dialectic/core.py`, `src/config.py` |
| Workspace-level reasoning | Partially implemented | Namespace context exists; no workspace agent planning across authorized peer evidence | `reasoning.py:426–457`; H: `src/dialectic/workspace.py` |
| Evidence validation | Implemented differently | Live row existence, namespace, quote, eligibility, recursive dependency and retirement checks | `reasoning.py:176–254`; fabricated/foreign probes pass |
| Conclusion kinds and uncertainty | Partially implemented | Certainty, premises, caveats, supersession, review metadata; no full typed claim-state lifecycle | `reasoning.py:256–365`; evidence suite |
| Independent corroboration | Partially implemented | Repeated assistant assertions cannot establish proof; no independent-source counting model | evidence suite; induction remains review-required |
| Evidence/dependency inspection | Partially implemented | Logical references and bounded recursive checks; no complete public dependency-management interface | `reasoning.py:135–254`; native graph tool |
| Correction/invalidation | Partially implemented | Logical status and representation invalidation; complete raw-copy/mirror propagation absent | retention suite; forgetting probe fails |
| Deterministic dreaming | Implemented differently | Conservative extraction, keyword suggestions, filtered card rebuild; no semantic model call | `reasoning.py:512–574` |
| Intelligent dreaming specialists | Missing | No model-assisted deduction/induction/card-refinement agents | H: `src/dreamer/specialists.py` |
| Dream triggers | Partially implemented | Session-end/manual maintenance plus time throttle; not turn-count/idle/scheduled persistent triggers | `provider.py:132–156` |
| Recoverable background jobs | Missing | Process-safe maintenance lock exists, not a persistent queue/lease/cursor/retry system | `reasoning.py:92–124`; lock tests |
| Dream history/readiness | Partially implemented | Last timestamp/result metadata; not per-job history, recoverable progress, or completion receipts | `_legacy.py:1593–1619` |
| Automatic user modeling | Partially implemented | Accepted peer-linked facts/cards; no evolving model-assisted representation | `reasoning.py:486–510` |
| Assistant modeling | Partially implemented | Assistant peers/raw messages exist; assistant text does not prove user facts, no capabilities model | `provider.py:115–121`; assistant probe passes safety only |
| Multi-agent private perspectives | Missing | Read-only shared durable grants exist; no independently enforced observer/subject views | `permissions.py:137–153` |
| Scoped shared durable knowledge | Implemented differently | Read-only namespace grants expose facts, not raw transcripts/graph; no implicit transcript sharing | namespace and security suites |
| FTS5 lexical retrieval | Implemented differently | SQLite Porter/Unicode, BM25/prefix lexical search and fallback | `_legacy.py:296–307,934–1015`; baseline benchmark |
| Semantic retrieval/embeddings | Missing | No embedding provider, vector storage, model version, rebuild or hybrid ranker | no optional integration implemented; future evaluation required |
| Temporal retrieval/reasoning | Partially implemented | Timestamps/recency ordering; no complete date-range/validity reasoning contract | `_legacy.py` retrieval; temporal intelligence untested |
| Automatic session summaries | Missing | No rolling short/long model summaries or durable summary checkpoints | H: `src/utils/summarizer.py` |
| Context assembly | Partially implemented | Prefetch durable memories; tool context adds evidence/turns; no unified token-budget allocator | `provider.py:99–106`; `reasoning.py:426–457` |
| Automatic/tools/hybrid recall modes | Partially implemented | Automatic prefetch and tools coexist; no explicit strategy/profile configuration | `_legacy.py:2153–2162`; native tools |
| Native Hermes tools | Implemented differently | Nine existing tool schemas, real CRUD/search/context/graph/review/portability; not Honcho tool-contract equivalence | `_legacy.py:2260–2270`; packaging/schema tests |
| Native Hermes lifecycle | Partially implemented | initialize/prefetch/sync/write/end/dispatch/schemas; replay, mirror and checkpoint gaps | `provider.py`; replay probe fails |
| Idempotent ingestion | Missing | New turn/message IDs on repeated native sync; multi-call writes are not one atomic receipt | replay probe fails; `provider.py:108–123` |
| Telegram lifecycle | Partially implemented | Generic native provider hooks usable; no real Telegram acceptance executed for advanced features | source contract only, live transport untested |
| Native reactive Talk lifecycle | Missing | Reviewed Talk plugin is cron-only; bridge/SDK paths do not prove unified native memory ownership | Talk `hermes_plugins/nextcloud_talk/adapter.py:173–181` |
| Lightweight operating profile | Partially implemented | Dependency-light SQLite/FTS5 deterministic base exists; no named profile selector | package manifest; baseline tests |
| Intelligent/Advanced profiles | Missing | Planned, not implemented model/embedding/worker presets | no cloud fallback should be added implicitly |
| Local/remote model selection | Missing | No per-task model router or explicit remote-data policy | requires future transport/model compatibility testing |
| Memory Guard/quarantine | Implemented differently | Full-payload heuristics, quarantined writes and recursive ordinary egress redaction | security suite; not a complete security guarantee |
| Namespace/runtime provenance protections | Implemented differently | Frozen operator grants, ID ownership, trusted runtime metadata, import downgrade | namespace/evidence/security suites |
| Forgetting across all derived/copy surfaces | Partially implemented | Retired message references/cards protected; synced turn copy remains recallable | forgetting probe fails; original raw evidence intentionally retained |
| Retention/purge | Partially implemented | Dry-run inspection and logical suppression; no approved physical purge scheduler | `reasoning.py:648–658`; no production cleanup performed |
| Native JSONL portability | Implemented differently | Checksummed scoped export/import, staged validation, provenance downgrade | portability/security/final contract suites |
| Native SQLite backup/restore | Implemented differently | Fresh-page scoped snapshots, validated logical restore/rollback | portability/final contract suites |
| Honcho data migration | Missing | No tested authorized Honcho adapter; public upstream create API cannot restore all derived state exactly | reference audit portability section |
| CLI administration | Partially implemented | CRUD/graph/review/guard/maintenance/backup/transfer/health; advanced identity/jobs/models absent | `cli.py`; packaging/CLI tests |
| Observability | Partially implemented | Sanitized warnings/status/integrity and maintenance result; no model usage/job/resource ledger | `provider.py:122–156`; database tests |
| SQLite concurrency/recovery | Implemented differently | WAL/FULL, bounded busy timeout, explicit transactions, process-safe maintenance lock | database/lifecycle/retention suites; workflow atomicity not established |
| Hosted control plane/billing | Not applicable to Hermes Local Mann Memory | Not required for an independent local-first provider | not an objective or dependency |
| Mandatory PostgreSQL/Redis/vector service | Not applicable to Hermes Local Mann Memory | SQLite remains required storage; optional intelligence must not replace it | local-first architecture constraint |

None of the missing optional intelligence components is classified “Requires optional dependencies”: adding an extra package alone cannot supply an implementation that does not exist. Optional dependency/license/performance selection is a future milestone deliverable.

## Executed baseline and newly reproduced gaps

Baseline regression suite: **187 passed**, Python 3.13.5, isolated HOME/HERMES_HOME/TMPDIR, no network/model calls in the probes. JUnit testcase count was reconciled programmatically: no skipped, failed, or errored cases. These tests validate existing contracts, not full intelligent-memory parity.

The new [synthetic probe runner](../benchmarks/intelligence_baseline.py) exercises the assembled public implementation, including native `sync_turn`. Its initial receipt is [intelligence-baseline.json](../benchmarks/results/intelligence-baseline.json).

- Passed: narrow authenticated preference extraction with exact evidence; namespace cross-session continuity; assistant text excluded as user fact; fabricated evidence rejected; foreign-namespace evidence rejected.
- Failed: exact-duplicate hygiene suppresses its active survivor; retiring a message-derived claim leaves the synchronized turn copy on ordinary recall paths; distinct same-namespace authors' equal statements collapse to one conclusion; repeated identical transcript event appends duplicate turns.
- Unsupported: model-assisted derivation, dialectic answers, general deduction, multi-source induction, semantic contradiction analysis, temporal reasoning, automatic session summaries, learned user/assistant models, directional perspectives, authorized session scopes, semantic retrieval, recoverable intelligent dream jobs, cross-platform identity linking.
- Honcho execution: **untested**, not passed, failed, or simulated.

The cross-session probe checks namespace continuity only, not a second session's authenticated authorization. The replay probe supplies a stable transcript event to the current provider API and checks searchable turn count, not atomicity across every message/receipt; the failing result demonstrates that this input is ignored, not that the API promises exactly-once delivery today. Failure means the requested acceptance behavior is not met. Unsupported rows are a static source-audit inventory pinned to the baseline commit, not dynamically discovered failures; each JSON row records its executed-probe or static-audit basis.

Run from a source checkout, with a separately prepared test environment and isolated disposable paths:

```sh
PYTHONPATH="$PWD" python benchmarks/intelligence_baseline.py
PYTHONPATH="$PWD" python benchmarks/intelligence_baseline.py --check
```

Both commands use fresh synthetic databases under TMPDIR; no production path/configuration is read. The first reports capability failures but exits successfully when the harness itself succeeds. `--check` exits nonzero for failed probes; exceptions are separately `error`, never an expected product failure. Unsupported functionality remains explicit. This is an offline Mann baseline, **not yet the requested complete two-engine comparison suite**. A pinned disposable Honcho service, authorized model, shared normalized fixtures, grounded-answer scoring and resource measurements remain required.

Additional source-supported risks, not runtime-confirmed here: pre-limit windows may starve older/quiet peers; review-required metadata is lost in ordinary prefetch formatting; builtin replace/remove mirrors do not invalidate previous copies; lifecycle writes span transactions; retirement-window overflow fails closed; read paths acquire SQLite write-intent transactions. Manual proposal approval is exposed through a model-callable tool: a `manual_review` marker does not establish authenticated human/operator approval. Acceptance must test whether unverified tool-approved content reaches automatic prefetch and preserve its caveats or exclude it. Their exact impact needs targeted regressions before fixes. Private source audit notes retain deeper investigative detail; no confidential deployment data is included in this publication.

## Actual performance observations

Single synthetic 1,000-row run on a shared aarch64 host, Python 3.13.5 / SQLite 3.46.1; no model or external service. [Machine-readable receipt](../benchmarks/results/storage-baseline.json). The inner benchmark is reproducible with isolated HOME/HERMES_HOME/TMPDIR and `PYTHONPATH="$PWD" python benchmarks/synthetic_portability.py --rows 1000`. Wrapper CPU/RSS/wall fields below are retained historical observations from a `subprocess.run` wrapper using `perf_counter` and the before/after `resource.getrusage(RUSAGE_CHILDREN)` counters; that wrapper is not shipped, and the inner script does not reproduce those wrapper fields. Reproduction means rerunning the workload, not matching timings.

| Operation | Measured wall seconds |
|---|---:|
| Bulk fixture insertion plus FTS build | 0.016784 |
| 100 lexical searches, total | 0.421587 |
| 100 direct lookups, total | 0.077471 |
| JSONL export | 0.086607 |
| Import preview | 0.237094 |
| Import apply | 0.441102 |
| Scoped SQLite backup | 0.144538 |
| Three processes, nine FTS rebuilds, wall | 0.368627 |

Exported/imported/scoped-backup counts were each 1,000; database integrity checks passed. Export size: 383,168 bytes. Timed wrapper: 1.971263 seconds wall, 2.121689 user CPU seconds, 0.154851 system CPU seconds, maximum child high-water RSS 27,632 KiB (not aggregate concurrent RAM).

These are actual single-run measurements, not estimates, speedup claims, CPU utilization percentages, or percentile estimates. The benchmark uses a reduced store composition and bulk SQL fixtures: it does not measure production provider ingestion, full guarded recall, context assembly, reasoning, dreaming, semantic search, database file size, model tokens, or privacy/accuracy outcomes. Those metrics remain unmeasured. An earlier instrumented attempt exited nonzero without retained stderr; independent reruns succeeded. Reliability under repeated contention has not been certified.

## Preservation, security and publication boundaries

Before edits, both discovered local repository checkouts were inspected for unpublished commits/tracked changes, and installed memory-provider source variants were inventoried and archived privately. The default modular plugin matched public main byte-for-byte; additional variants were preserved, not overwritten. This is local source-preservation coverage, **not** a fleet-wide inventory or proof that unreachable machines have no unpublished changes. No production database was opened or initialized for the audit; therefore no database backup or production schema migration was performed or claimed.

This increment changes audit documentation and offline evaluation artifacts only. Existing SQLite/FTS5 storage, Memory Guard, namespace policy, review/quarantine, evidence checks, tools, native provider entry point, maintenance and portability code remain unchanged. No release, deployment, core-Hermes modification, production restart or destructive cleanup is authorized by this audit publication.

Final-increment verification: **191 tests passed** in a frozen source snapshot under isolated homes, including four harness-correctness cases; the actual capability probes separately returned **5 passed, 4 failed, 14 source-audit unsupported, 0 errors**, Honcho untested. Documentation checks, fatal-error Ruff, sdist/wheel builds, archive artifact checks, and isolated installed-wheel imports/plugin installation passed. Complete public-manifest secret scanning included tests: five candidates were inspected and classified as unchanged synthetic credential fixtures; no new-file secret candidates or private-infrastructure pattern matches were found. These heuristic checks are not comprehensive DLP. The installed-wheel environment's packaging tool was updated after its initial dependency scan found advisories; a repeat scan reported none for audit-eligible packages. The local Mann distribution was not listed on PyPI and was skipped by that advisory service; it declares no mandatory third-party runtime dependencies. No verified-secret Git history scan or live transport acceptance was performed. Detailed investigative and scanner receipts remain private.

The high-severity Bandit gate found no high-severity issues, while its inventory still contained low/medium findings. None of these checks is a security certification. Guard heuristics do not establish perfect DLP, prompt-injection resistance, truth, secure erasure, or authentication.

## Milestone acceptance gates and proposed architecture

The following is a proposed implementation contract, not completed functionality. Advance only when each milestone's executable acceptance criteria pass. Preserve SQLite and all existing public tools; use versioned additive migrations on disposable fixtures first. Names, usernames, role labels and model output must never authorize identity linking or data access.

1. **Audit:** pinned inventories, matrix, baseline regressions, reproducible negative probes and explicitly untested reference execution. This source-audit increment supplies these artifacts; full two-engine quality testing is not complete.
2. **Workspace/identity/scopes:** workspace and namespace grants compose; immutable canonical person/assistant IDs, issuer-qualified accounts, explicit administrator links/revocation, session memberships, scope membership and observer/subject views. Migration maps existing namespace IDs without reassigning ownership. Negative tests include same-name users, cross-channel ID collisions, empty/revoked scopes, shared facts without transcripts, read-only grants and cards/summaries outside a scope. Repair duplicate-survivor semantics and define scalable forgetting before adding derived copies.
3. **Hermes lifecycle:** one ingestion owner per route; versioned authenticated principal/event envelope; stable source IDs, digest conflict detection and transactional append/receipt; no content-only deduplication of legitimate repeated statements. Exercise real MemoryManager registration before initialize, repeated/out-of-order turns, partial-write crashes, session end/soft release/reset/resume/branch/rewind/compression, bounded drain and native mirror correction/removal. Require provider/runtime compatibility; do not invent core provenance kwargs.
4. **Derivation/evidence:** persistent authorized extraction jobs; deterministic and optional model adapters; original source IDs; evidence eligibility/quote/role checks; sensitive/consequential inference review. Model-generated confidence is not a calibrated probability. Independent-source accounting and no fabricated or quarantined premises. Correct and forget every linked copy, derivative, card and cache, retaining operator-controlled raw evidence according to explicit policy.
5. **Dialectic:** bounded retrieval/evidence/graph passes, typed evidence-supported responses, uncertainty, per-depth pass/token/time limits and tested deterministic fallback clearly distinguished from model reasoning. Local-only default; remote processing requires explicit operator consent and must not silently fall back externally.
6. **Dreaming:** persistent recoverable SQLite jobs, per-workspace/perspective conflict fencing, retries/leases, cursors/fairness, manual/end/turn/idle/schedule triggers, original evidence retention and before/after history. Fault-inject crashes and concurrent workers.
7. **Modeling:** distinct cards and detailed representations with source refs; user/assistant/directional/disabled observation; inspect/correct/disable/remove; no unsupported psychological/sensitive profiling. Same-namespace multi-agent isolation must be tested through retrieval and automatic injection, not just tools.
8. **Optional semantics/context:** evaluate actual local model/SQLite-vector licensing, arm64 resource cost and maintenance; version embeddings and safe rebuilds; hybrid lexical/vector ranking; token-aware recent messages, summaries, cards, evidence, projects and decisions. Quarantine/forgotten/scope filters apply before ranking and across all injected context.
9. **Platforms:** coordinate with reactive native Talk Gateway work; authenticate Talk ingress and retain `build_source` provenance. Telegram and Talk must share the lifecycle contract, not transcripts by default. Distinguish intake, native admission, execution, memory commit and positive remote-delivery receipts. Exercise fixtures, real native runtime, then explicitly authorized live chat readback separately.
10. **Comparison/release preparation:** equivalent synthetic datasets against both pinned engines, accuracy/evidence/temporal/correction/forgetting/access tests, latency/CPU/RAM/DB/token measurements, optional-dependency/license evaluation, migration/rollback drills, complete diff/privacy/security review. Publish verified source to main; do not create a release or deploy disruptive changes without approval.

The source audit identified reference documentation/implementation differences: the active Honcho deriver is explicit-only; richer deduction/induction is performed through dreaming. Reinforcement counts do not prove independent evidence, evidence output is retrieval telemetry rather than per-answer formal proof, and deletion is asynchronous with residual-data limitations. Implement the applicable experience, not those limitations or unverified security behavior.

## Migration and rollback

This audit increment has no data migration. Existing databases, configuration and schema versions remain valid and untouched. To roll back these audit artifacts, revert the audit commit on main through ordinary forward history, retaining the reports privately if useful; do not reset shared history or force-push. No service restart is needed for documentation/benchmark rollback. Future database changes require a consistent authorized backup, additive migration test, cross-namespace preservation checks and an exercised restore in a disposable target before production approval.

Physical erasure, copies in old backups/exports, provider retention and private transcript copies are separate retention obligations; no automatic cleanup is performed here. Restore can also downgrade imported provenance and reintroduce pre-correction state unless durable tombstone reconciliation is designed and tested.

Recommended next milestone: Milestone 2, beginning with executable isolation/identity/scope and retirement acceptance tests. Do not add model reasoning on top of ambiguous ownership or incomplete forgetting.
