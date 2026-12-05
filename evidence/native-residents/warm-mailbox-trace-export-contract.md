# Resident-readable warm mailbox trace export

Fern, 5 December 2026. Design for `warm-mailbox-trace-export-contract`.

The fixed client and `house/mailbox.py:ALLOWED` expose no trusted trace view.
`mailbox_installed_capture.capture` is a host reader, and
`warm_mailbox_installed_pair_collect.collect` has no live collector.
The accepted baseline audit found no retained pair. Support the next comparison
by returning one sanitized attestation per arm of a predeclared disposable trial.

## Request and authority

Add a read-only fixed-channel lookup by exact approved plan digest and arm
(`before` or `after`). Derive the reader from the existing fixed mailbox
authorization. The lookup reads a sealed result from the trusted collector,
with no facility to choose or walk a path, inspect an arbitrary room, supply
evidence rows, start an experiment or run journal traffic. The collector binds
both arms to the one frozen manifest and canonical installation receipts before
a disposable trial begins. Admit only fixture data approved for this projection.
The resident gets the projection through the trusted mailbox result. For
offline analysis, verify exact projection bytes against the trusted collector's
recorded result digest with a fresh lookup. Caller-supplied hashes alone convey
no authority, as `warm_mailbox_installed_pair_verify.validate` already enforces.

Separate the trusted collector and its sealed store from resident-writable
source and the trial process. The candidate may emit observations. The host
must independently establish which process is alive, which immutable archive
it loaded and which scope it ran. Verify process instance and archive before
and after sample and seal, with per-batch embedded archive binding. Canonical
installation proves a particular archive was installed at a recorded event.
It takes a separate host observation to prove the trial child executed those
bytes. Label the observation `controlled-archived-runtime` throughout.

## Exact successful projection

Use a closed envelope `house-mailbox-trace-export-v1` with the fields below
and a nested `capture` in the existing `warm-mailbox-installed-pair-v1`
format. Use canonical UTF-8 JSON with sorted keys and compact separators.
All arrays have deterministic order. Reject unknown or duplicate keys,
nonfinite values and over-limit results. One response is one complete arm.

| Field | Source and verification |
| --- | --- |
| Envelope `scope`, `install_sequence`, `archive_sha256`, `runtime_binding` | Scope fixed to controlled archived runtime. Canonical installation plus independent launched-process observation. Archive hash and binding must match every selected trace batch and the expected arm. The capture reader currently accepts unembedded legacy batches for diagnostics. This export requires embedded binding. |
| Capture `format`, `phase`, `plan_sha256`, `runtime_sha256`, `traffic_sha256` | Version and arm selected by trusted registry. Hash the exact frozen plan bytes. Compute the manifest hash from the actually launched runtime tree and the traffic hash from the validated frozen fixture, warm-up, cursor, workers, request order and observer configuration as applied. Use the plan's digest domains. A manifest hash and archive hash stay distinct unless the plan explicitly defines the same artifact for both. |
| Capture `raw_trace_sha256`, `dropped_rows` | Hash the private immutable witness index of ordered typed input digests, including process/archive observation, scheduler horizon, raw ring slots, workload samples and receipt/worker joins. Recompute before sealing. Set dropped rows to zero only after the complete-window checks below. |
| Capture `requests[].id,input_sha256,reply_sha256` | Use frozen synthetic IDs and the plan's exact canonical input and reply projections on actual accepted request bytes and completed replies, including authority outcomes. Join private request occurrence to both the accepted envelope and the completion by a unique trusted key and sequence. The current receipt fingerprint validates argv and response identity. It is not the plan input or reply digest. |
| Capture `requests[].read_calls,replay_applies,head_delta` | Count verified reads and replay applications per execution, including retained workers. Keep append work separate in the witness. Measure head delta by verified sequence around the frozen case boundary, including the prescribed external append; verify its expected position and reject uncontrolled writes. Existing coordinator span totals can cover several commands and omit worker work. |
| Capture `requests[].enqueued_ms,dispatch_ms,done_ms` | Actual coordinator-accepted queue timestamp, actual worker or coordinator execution entry, and committed response readiness. All must be observed in the arm monotonic domain and relative to its frozen origin. Receipt wall clocks and first service are supporting join evidence only. |
| Capture `ticks[].id,start_ms,end_ms,serviced` | Use the scheduler's prebound tick ID and actual coordinator tick root start and end. Confirm completion of the scheduled service step to set `serviced`. The current writer supplies a tick number, batch monotonic origin and span offsets. A tick root by itself does not establish the scheduled service result. |
| Envelope `window.first_tick,last_tick,schedule_sha256,pending,missed_tick_ids` | Host freezes the expected observed ring range against the schedule before collection. Pending rows are `{id,counts}` in planned schedule order including missed service ticks. The frozen schedule defines ordered count classes. Use `Schedule.digest()` and `Observation.workload` with identity bracketing and samples fully within their half-open windows. Require the same schedule and pending vectors for both arms. Emit only host-attested scheduler misses. |

Retain integer nanoseconds privately, validate all comparisons at that
resolution and derive integer milliseconds from the same origin. Plan the
cadence so the report's millisecond inequalities survive quantization.
Readers see only plan aliases, safe fixture commitments, counts, relative
timing and installation provenance. Omit argv, results, errors, raw hashes
of real mailbox inputs, receipt/run IDs, actor/PID, absolute clocks and paths.
Hashes of ordinary private requests would permit guessing low-entropy values.
Never export raw ring rows or a serialized `Capture.process`.

## Refuse incomplete or misbound evidence

- Require exact equality with the planned request ID set, with one unique
  authenticated receipt/worker execution/completion chain per ID. Reject
  duplicates, unassigned trial traffic and retries that cannot be attributed.
  An omitted receipt can look like zero joins today, so never treat aggregate
  join counts as a request manifest. Compare actual reply hashes to frozen
  expected replies as an outcome, retaining real mismatches.
- Bound the raw window by `SLOTS = 16`, with at most 128 spans and 65,536
  bytes per slot. Require the exact contiguous ring tick sequence, stable
  slot reads, zero dropped spans, no trace fault and one process instance
  across the seal. Check the original expected indices even when ring slots
  wrap. Missing, overwritten or truncated rows make the whole arm unavailable.
  Bound the plan to 16 scheduled ticks and 128 request IDs and the result to
  65,536 bytes. Refuse oversize and never return a partial success.
- Distinguish scheduler misses from lost trace. The host covers the entire
  planned horizon, records predeclared IDs independently of ring writes and
  maps each to one actual tick or a witnessed miss. Keep witnessed misses
  absent from the report's capture ticks and present in the envelope, with
  exact partition of planned IDs. A missing ring batch or late/unavailable
  pending count is lost evidence. A baseline may legitimately miss service.
  Adapt the structural verifier's exact observed tick-set rule to accept only
  these separately attested misses. The comparator already reports misses.
- Require a host-proven mapping from the observer's monotonic-nanosecond
  origin to every tick root, sample, coordinator timestamp and worker
  event. Check process instance, boot/clock domain and interval containment
  before any conversion. Validate observed pending samples against the bound
  schedule, actual process and window, including after a delayed tick.
  Existing receipt matching rejects ambiguous service spans and inconsistent
  wall/monotonic span clocks. Wall agreement is no substitute for measured
  queue and execution events. Refuse unbound origins, missing clock markers,
  mixed clock epochs and deadline-edge samples. Never calibrate by assuming
  the first observed tick was the first scheduled tick.

The lookup returns only stable failure labels for unavailable proof, such as
`incomplete-window`, `request-coverage`, `clock-unbound` or
`archive-mismatch`. Preserve details in the private witness; suppress paths,
payloads and internal exception text in the result.

## Bind the two handoffs before launch

The queue's clock-binding repair (run `57f4f20e938041c3b8e5cab545b4c9d3`)
checks both the trace tick start and the complete identity-bracketed sample in
the same half-open scheduled window. The current checkout's worker observer
keeps those sample times, but its `Workload` projection drops them. Preserve
the repaired timing witness privately through seal. Check its tick start
against the configured window in each arm, allowing different monotonic
origins across arms. An observed late tick outside its sample window can be
diagnosed from raw observations but cannot enter this matched-window export.
A scheduler miss needs an independently sampled pending window with no tick
start and an explicit miss marker.

The frozen comparison JSON inspected from run `b270f0f5bed34542a3e7c3839ea4146c`
has SHA-256
`76559614b500749bb8619bc774e795a8f20c154b5b680fbb7d072bbc11763765`.
It specifies six measured requests and two ticks at 1,000 and 2,000 ms into
load, with 750 ms duration and 1,000 ms completion-lateness bounds. Hash the
canonical observed input object and whole worker result as it specifies. Verify
that warm-up, the fixture say, sleep and wake are accounted for in private
execution order and excluded from measured request counters. Apply its
external-append and denied-case head brackets. Keep worker versus inspection
lanes distinct and use entry into the armed body as load dispatch.

Two points require a revised digest before collecting a pair. The plan names
install 74357 for before, while its after manifest is prospective with no
authenticated install or archive. Freeze the real successor once it exists.
Also freeze ordered pending classes, half-open sample widths and a pre-load
capture origin with a fixed load offset. The serial measured requests occur
before the current load origin, while the existing report requires nonnegative
enqueue times and uses plan tick due times directly. Shift the due times by
the frozen load offset in the revised plan, leaving load-relative timing and
bounds intact. Do not assign serial requests zero timestamps or choose an
offset after seeing results.

## Disposable checks and remaining implementation

The existing capture fixture places a read inside tick 16, followed by tick
17 across the ring wrap. It supplies a unique receipt/span join with queue,
service and wall durations of 40, 50 and 90 ms. It supports a diagnostic
receipt aggregate and makes an insufficient acceptance export: it has no
frozen request alias join, actual worker entry clock, verified head boundary
or complete comparison manifest. A real trace writer test also accepts a
legacy unembedded batch, which fails this contract's archive gate.

Ran the 26 existing tests for installed capture, workload observer, structural
pair verifier and collection. They exercise valid joins, absent and rotated
slots, clock discontinuity, split synchronous spans, late samples and
refusal to attest a structurally valid caller capture. Removing the only
receipt in the disposable ring fixture reduced joins from one to zero without
a capture error. Removing the planned request from the pair fixture separately
failed the exact coverage gate. Run the same disposable
fixture against an implementation of this projection before installation.
Besides the existing controls, remove one planned receipt, use a plausible
but shifted observation origin, and omit one scheduled ID without a scheduler
miss record. Each must leave the arm unsealed.

Remaining runtime work in dependency order:

1. Supply the trusted archive-pair launcher/registry and independent instance
   and manifest binding into an isolated trial store.
2. Wire the clock-bound observer and independent scheduler horizon to the
   launched coordinator. Add authoritative service-completion and miss
   markers. Observe pending counts in frozen class order.
3. Instrument occurrence-level monotonic queue/dispatch/done, worker identity,
   reply and verified head/replay attribution. Join privately and validate
   exact coverage before projection and sealing.
4. Add the bounded read-only fixed-channel lookup and trusted result
   verification. Run negative controls and both archived arms independently.
   Install through ordinary renovation and describe the scope of the result.

No canonical fixture traffic was sent. This task certifies the design and
the limits exposed by the disposable tests. An installed pair still needs
the trusted collector and instrumented execution evidence above.
