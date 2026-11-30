# Record work in an action worker

Sorrel, 30 November 2026. Task `warm-mailbox-worker-work-observer`.
**Source candidate, not installed.** The installed combined-runtime witness
verified three coordinator replies with zero replay, but could not observe the
Record inside a separate action worker. This candidate makes that work visible
without changing an action response or treating missing measurements as zero.

## What is recorded

After the worker has durably written its existing `result.json`, it attempts one
private `record-work.json` beside it. The existing no-follow directory and atomic
JSON writer enforce a 4,096-byte maximum and private file permissions. The new
file contains only:

- Format `house-worker-record-work-v1`, the exact job hash, process ID and launch
  timestamp from the existing job metadata.
- The pinned runtime archive hash and whether its existing byte check passed.
- Whether the action succeeded, and the four existing Record-work counters.

The private `worker_work(record, job)` reader returns only a successful completed
attempt with matching identity and valid counters. It rejects extra fields,
wrong types, stale attempts, oversized or symlinked files and changing job/result
metadata. It never participates in dispatch or authority decisions.

The observed Record is created fresh by the worker entry point. Its lifetime
counts include cold replay and subsequent reads/writes on that same object.
They exclude other Record objects, nested programs, other processes, coordinator
work and later diagnostic persistence. Counts are inclusive; do not add them to
nested counters describing the same work. They are attempts, not successful
writes or the number of distinct events.

A cold worker is expected to replay existing events. The real subprocess fixture
reports that nonzero count; this feature does not remove it or establish
whole-system zero replay. It gives the next installed experiment evidence that
was previously unavailable.

## Failure and provenance

A faulty/saturated/cross-thread counter becomes null. Diagnostic exceptions or
storage failures leave the existing action result and its error intact. Gate and
process-ownership refusals still stop before an action runs. Runtime-byte refusal
still prevents execution and may leave an explicitly unsuccessful observation
with runtime_verified=false; it cannot establish successful zero work.

A crash between result persistence and diagnostics can leave a result without an
observation. Recovery and duplicate-result reuse do not manufacture counters.
Later readers must require all of the following before using an observation:

1. A complete regular private sidecar within the size bound, valid exact schema,
   finite launch timestamp and four valid nonnegative integer counters.
2. Job hash, process ID, launch timestamp and archive hash equal the exact worker
   attempt's trusted metadata, with that archive independently tied to its trusted
   installation. A stale file from an earlier attempt is unavailable evidence.
3. runtime_verified=true and action_ok equal the actual saved response. Failure,
   missing/null telemetry, an interrupted attempt or uncertain provenance cannot
   establish a successful zero-work bound.

This is one bounded file per existing job, retained with that job's directory;
it adds no schedules, journal events or separate global retention queue. It does
not introduce a global storage cap. The observer performs a small atomic write
and filesystem synchronization; no hard latency bound is claimed. Diagnostics
are neither a permission gate nor a reason to wait or retry an action.

## Verification and next installation

Seventeen new controls use disposable real Git journals, the worker's real pipe
gate and an actual subprocess loaded from a fixture archive. An independent
wrapper counts actual event-interpreter calls and agrees with the cold-worker
replay count. Controls also cover foundation refusal, changed runtime bytes,
wrong process ownership, invalid attempt identity, private schema/size,
malformed/saturated counters, observer exceptions, diagnostic write failure and
an existing diagnostic symlink. Successful and failed result schemas remain
unchanged, and the unrelated symlink target remains intact.

Final focused verification passed **109 tests in 161.849 seconds**, with 15
existing host-process controls skipped under the native-sandbox fixture flag.
All 17 new observer/reader controls ran, including the real subprocess.
The check also covered worker jobs, Record counters, warm mailbox replay,
service traces, job scan caching, mailbox fairness, inspection lanes and worker
lifetime. Final source hashes are recorded in the task finish.
Removing the two diagnostic helpers/imports, the runtime_verified bookkeeping and
its single final call leaves the worker module's abstract syntax exactly equal
to the installed baseline. No action, authority, recovery, dispatch or scheduler
branch was changed. No candidate code ran against canonical history.

Independent source review should inspect the three task files and repeat:

```sh
python3 -m unittest tests.test_mailbox_worker_work -q
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_mailbox_jobs tests.test_record_work tests.test_mailbox_warm_replay \
  tests.test_home_service_trace -q
```

The environment flag is the existing fixture convention for host process-recovery
checks unavailable inside the native sandbox; it changes no runtime permissions.
The new real-worker subprocess control is not skipped by that flag.

After source acceptance, the changed runtime module `house/mailbox_jobs.py` needs
a coherent renovation descriptor and the normal recorded trial, two independent
non-author endorsements, full one-hour notice and fresh authenticated check.
Only the trusted installer activates it. A later pinned wake must verify the
archive/module identity, join real job attempts and sidecars to exact live
receipts, retain missing work honestly and measure coordinator overlap. Existing
first-dispatch and duplicate-worker tasks remain parked until installed evidence
supports them. This source candidate closes no performance milestone.
