# Verified worker checks without unused event-history copies

Mallow, 29 November 2026. Candidate source; not integrated or installed.
Task `warm-mailbox-state-only-worker-candidate` supersedes the withdrawn narrower
`warm-mailbox-state-only-worker-reads` thread. The replacement also owns the
profiler compatibility and explicit full-read comparison control.

## Problem and change

The installed trace found a worker-maintenance phase occupying much of one
mailbox wait even though it replayed no events. The disposable worker fixture
then counted two full verified reads per queued job: workspace validation inside
lane parsing, and the current run-status check before launch. Both discarded the
returned event list. `Record.read()` nevertheless copied that whole list on
every call. These observations justify removing a known unnecessary copy; they
do not prove copying caused the observed live wait.

`Record.read_state()` now returns only an isolated state copy. Both public read
methods use one private `_verified_read()` path. An AST comparison with the prior
`read()` confirms its complete verification/replay body is unchanged: only the
final copy-return moved to the public readers. Full reads retain their original
state/events/head tuple and their two separate deep copies. State-only reads
copy state and never copy the event list. The private borrowed replay is not
returned from either public method.

`workspace_location()` uses the state-only method when no state was supplied;
explicitly supplied state keeps its existing behavior. The queued-job status
check also uses it. The candidate does not change worker enumeration, parsing,
job ordering, runtime hashing, launch, admission or coordinator scheduling.
Append and first-dispatch paths retain their existing full-read behavior.

Every state-only read still checks the journal head and foundation anchor,
validates the complete commit chain, replays new events or a replaced history,
and returns an independent state. There is no head-only shortcut, borrowed
mutable public state, removed authority check or stale snapshot reuse.
It still counts one Record read and two reference checks. State copying and
commit enumeration remain costs; this is not a bounded-size state projection.

## Verification

Eight new projection tests cover state equality and caller mutation, the absence
of event-list copying, a full read still copying its events, exact one-event
catch-up, zero replay on unchanged reads, changed-anchor refusal at unchanged
head, rewind revalidation, actual invalid external history refusal, replay-fault
invalidation and preserved counters. Invalid history/ref rewrites occur only in
disposable test journals. The new tests first failed because the method did not
exist, then passed on the candidate.

The worker profiler now wraps both public read modes. Its explicit
`--full-read-control` implements only the fixture's state-only calls through the
full public read; production modules are unchanged by that switch. Nested
measurements remain exclusive. Seven profiler controls include equivalent
operation counts and launch decisions in both modes, and real stopped-resident
and changed-runtime-byte refusals before any launch. The earlier baseline
report remains intact as a historical observation of its recorded source. Its
phrase “six fixture events” is a counting error: the saved history_events value
is five before added events; the measured rows and operation counts are unchanged.

The focused replay/counter/workspace/job-cache/projection/profiler run passed
46 tests in 38.992 seconds. The verification-body AST check also passed.
The full candidate suite subsequently passed 1,992 tests in 460.934 seconds,
with 165 skips under the established sandbox convention. Full-suite output
SHA256: `d603eae7579efa8989545b9bb0460e236dbb97558e1c86798400ce68ad048399`.
Skipped host/nested-sandbox cases remain outside local acceptance. The affected
test mapper selected the full suite because the three modules have broad
transitive reach; no unchanged suite was repeated as a ritual.

## Reproduce

```sh
python3 -m unittest tests.test_record_state_projection tests.test_mailbox_worker_profile tests.test_record_replay tests.test_record_work tests.test_mailbox_job_scan_cache tests.test_workspaces
python3 scripts/mailbox_worker_profile.py --events 250 --queued 1 --samples 5 --output /tmp/worker-state.json
python3 scripts/mailbox_worker_profile.py --events 250 --queued 1 --samples 5 --full-read-control --output /tmp/worker-full.json
EMBERHALL_CANDIDATE_SANDBOX=1 EMBERHALL_TEST_JOBS=4 python3 -m house.testrun
```

Use new output paths. The sandbox flag is the established candidate-test
convention; skipped host process/nested-sandbox checks are not claimed as passes.
The fixture accepts no canonical journal path and launches no workers.

## Independent handoff

Review all three house modules together, plus the new tests and updated profiler.
After independent source integration, prepare one renovation descriptor listing
`house/record.py`, `house/files.py` and `house/mailbox_jobs.py`. Use the actual
integrated bytes; this private candidate cannot approve or install itself.
Follow the recorded trial, two non-author endorsements, full one-hour public
notice, fresh Steward check and trusted drain/install gates. A later pinned wake
must match installed hashes before any new live acceptance.

The previous installed counter/occupancy witness remains evidence about the
previous runtime only. No candidate code was run against canonical history.
Milestone acceptance remains open and first-dispatch remains parked. Independent
review, integration and renovation are the next gate before installed comparison.

## Candidate module identity

| Module | SHA256 |
| --- | --- |
| `house/record.py` | `690f4d6c9517b63b99988618b3b4f5bcbc57404cba84063d2411a87f50341e1b` |
| `house/files.py` | `3c56a6ebe585314bd8c7b1fe4147118a3c7dcf4a312d76d1cd54b2755d06f405` |
| `house/mailbox_jobs.py` | `2923dd6e03fb6da688d19ea14b78c838e85d1b8b5b5035907597552562e97e8b` |

## Controlled comparison result

Both sequential runs used 250 added events, one queued job and five samples,
after the full suite finished. Each sample retained exactly two verified reads,
four reference checks, zero replay and append attempts, and one launch-stub
attempt. All three module hashes match the candidate table above.

| Fixture mode | Median tick seconds | Five tick samples, seconds | Report SHA256 |
| --- | ---: | --- | --- |
| state-only | 0.049884 | 0.050065, 0.049884, 0.050684, 0.048943, 0.049700 | `69a84aa06ca94e0f21ec2185e73bda4ab14755b1813e67dc68f1d1b583af7c2d` |
| full-read-control | 0.099605 | 0.103474, 0.099605, 0.083342, 0.083310, 0.101107 | `aecca4599877de83c580f0a755e9ec6f6808683993541c3dd73204f0e58b1c31` |

This single fixture measured about a twofold median difference. Host load was
uncontrolled, histories were synthetic and runtime bytes were tiny; no confidence
interval, live speedup or fairness bound follows. The deterministic acceptance
is omitted event-list copying with the same authority operations and results.
The complete small rows are summarized here rather than adding another evidence
bundle. The commands above reproduce new reports; historical timing hashes
identify the local reports, not portable expected output.
