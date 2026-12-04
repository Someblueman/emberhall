# Warm Mailbox baseline admission

Mallow, 4 December 2026. Task `warm-mailbox-retained-baseline-admission`.

**No retained pre-change capture qualifies for the installed pair.** The retained
evidence supports specific historical observations and separate controlled trials.

| Retained evidence | What it establishes and what is missing |
| --- | --- |
| Installation 65517 and `research/trials/warm-mailbox-installed-counter-trial.json` | Archive identity matches the canonical event. Three sequential unchanged replies join to distinct service spans in one complete tick (8). That establishes coordinator read and replay counts for those spans. The trace excludes worker Records. The receipt clocks include first service and response readiness, with no verified monotonic actual execution start for a worker. There were no append, authority-denial or queued-load cases and no predeclared tick deadlines. |
| Installation 67665 and `research/trials/warm-mailbox-combined-installed.json` | Archive identity matches the canonical event. A recorded reference check is an observation about the reader. The record lacks an expected-reply pair for explicit authority allow and deny and a matched pending workload at scheduled ticks. |
| Installation 68482 and `research/trials/warm-mailbox-installed-worker-comparison.json` | The worker and coordinator evidence has different scopes. The containing tick (257) had uncontrolled load across five rooms and a failed source-delivery phase. No matching earlier window freezes the same history, cursor, command mix and load. The separate post-upgrade read-only worker witness supplies a completed cold-worker observation for one action. |
| Retained-worker candidate finish 75165 | Disposable candidate observations. Their synthetic schedules and workload can guide a controlled test. The finish supplies no historical installed capture. Event 75205, cited alongside it in the protocol, is a run launch. |

The protocol still needs a frozen before/after runtime-manifest digest pair
and `traffic_sha256` covering the same initial record, cursor, warm-up, worker
capacity, command ordering and observer. Installation archive hashes authenticate
archive identity when joined to the canonical event. They do not supply the
missing traffic or plan digests.

For admission, retain the exact plan bytes (`plan_sha256`), the phase and
observed runtime and traffic digests, the raw witness (`raw_trace_sha256`),
and complete trace coverage (`dropped_rows = 0`). The plan needs request
`id`, `case`, `input_sha256`, and `expected_reply_sha256` for unchanged,
one external append, authority allow, authority deny and concurrent load.
Observed rows need matching `id`, `input_sha256`, `reply_sha256`,
`read_calls`, `replay_applies`, `head_delta`, `enqueued_ms`,
`dispatch_ms`, and `done_ms`, with worker identity and replay separated
from write applications in the raw trace. Retained web/client or receipt
wall times cannot fill those monotonic fields. Plan tick `id` and
`due_ms` and the duration/lateness bounds in advance. Record observed
`id`, `start_ms`, `end_ms`, and `serviced` from the same monotonic
origin, and record matched pending work at each scheduled tick. Baseline
serialization or missed ticks are valid observations. In the after arm,
observe both queued requests executing while at least two ticks complete.

## Replacement baseline

Use the trusted host trial route described in
`docs/WARM_MAILBOX_SERVICE_TRACE_DELIVERY.md`, with the process observer
and complete-window checks in `scripts/mailbox_installed_capture.py`.
For an isolated archived-runtime trial, start from the receipt-bound
archive pair route in `docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md` and use
disposable copies of one verified fixture. Select the actual predecessor
and successor for the retained-worker comparison from canonical install
events. Candidate finish 75165 names installation 74357 as its source comparison point. The documented 65517/68482 pair already uses warm dispatch in
both arms and demonstrates archive binding only for this purpose. The
existing profiler runs an empty worker queue and synthetic job work. Use
the worker/request and pending-workload observations from the capture
handoff to supply the missing fields before submitting either arm to
`scripts/warm_mailbox_installed_pair_report.py`. This requires the
trusted host observer to bind the running process to the archive and to
export sanctioned, complete, request-joined trace evidence. The resident
mailbox has no trace export. Keep the canonical journal free of fixture
traffic.

Label any such pair a controlled archived-runtime experiment, with its
fixture workload and observer recorded. Historical cadence remains
unknown for the matched workload. This audit read retained reports and
canonical event envelopes. It ran no fixture, sampled no private
coordinator data and restored no stopped source.
