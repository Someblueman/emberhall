# Warm Mailbox installed comparison

The offline comparator is `scripts/warm_mailbox_installed_pair_report.py`.
This handoff establishes the capture contract. There are no verified installed
captures in this task. The retained-worker disposable replay and load witness
in journal events 75165 and 75205 is prior evidence for the candidate.

## Prepare one comparison before capture

Use the same disposable initial record, starting cursor, workload, warm-up,
worker capacity, tick schedule, and observer setup on both sides. Witness the
actual installed pinned runtime separately in each phase. Coordinate with the
retained-worker renovation and later-wake verification for the pre-install and
post-install windows. Keep the canonical record out of fixture traffic. If the
pre-install window has passed without a suitable trace, report that gap and
seek an approved trial path for the baseline.

Freeze a UTF-8 JSON plan before collecting measurements. Its fields are:

| Field | Meaning |
| --- | --- |
| `format` | `warm-mailbox-installed-pair-v1` |
| `runtime_sha256` | Object with `before` and `after` SHA-256s of the trusted runtime manifests |
| `traffic_sha256` | SHA-256 of a retained manifest specifying the initial fixture, commands and their ordering, warm-up, load, and observer settings |
| `requests` | Rows with unique `id`, `case`, `input_sha256`, and `expected_reply_sha256` |
| `ticks` | Rows with unique `id` and strictly increasing `due_ms` |
| `max_tick_lateness_ms`, `max_tick_duration_ms` | Pre-agreed positive bounds for due-to-completion delay and tick duration |

Use these request cases:

- `unchanged` follows warm-up, with the verified head unchanged.
- `external-append` follows exactly one verified external event since the previous read by the same worker.
- `authority-allow` and `authority-deny` have explicit expected outcomes, with no head change during the request. Use allowed and forbidden read-only operations with the same subject and fixture permissions on both sides.
- `load` contains at least two independently dispatched requests. Queue both before at least two scheduled tick deadlines in both phases. In the post-install capture, both requests must be executing while those ticks complete. The baseline may serialize dispatch or miss service.

Hash each request input and expected reply using UTF-8 canonical JSON with
sorted keys, compact separators, and no nonfinite numbers. Define the input
and reply projections in the traffic manifest. Keep actor, operation, scope
and substantive arguments in the input. Keep result or error, authorization
decision, returned content and relevant state in the reply. Normalize
fixture-specific identifiers consistently and omit timing and transport
metadata. Commit to the expected replies before capture.

## Save observations

Each capture contains the same `format`, its `phase` (`before` or `after`),
`plan_sha256` of the exact plan file bytes, observed `runtime_sha256` and
`traffic_sha256`, `raw_trace_sha256` of the saved witness, and `dropped_rows`
(equal to zero for a complete trace).

Each request row contains its `id`, observed `input_sha256`, `reply_sha256`,
verified `read_calls`, `replay_applies`, and `head_delta` since the applicable
verified fixture head. Count replay applications across the request execution
path, including worker-side work. Preserve worker identity and separate replay
from write applications in the raw trace. Record `enqueued_ms`, `dispatch_ms`
(actual start of execution), and `done_ms`.

Each observed tick row contains `id`, `start_ms`, `end_ms` and `serviced`. Set
`serviced` true only when the observer sees the scheduled coordinator service
step complete. Keep missed ticks absent from the capture so the report lists
them. Use integer milliseconds relative to the same monotonic capture origin
for request and tick times. Choose timing intervals large enough to establish
ordering at that resolution.

Run:

```sh
python3 scripts/warm_mailbox_installed_pair_report.py plan.json \
  --before before.json --after after.json
```

Exit 0 means the supplied pair met the plan. Exit 1 means a matched pair failed
at least one criterion. Exit 2 rejects malformed or mismatched inputs. Exit 3
means one or both captures are outstanding. The report lists replay counts and
tick failures for each phase. It tests absolute post-install bounds without
requiring a baseline failure.

The independent reviewer should verify the raw trace hashes, runtime manifests,
normalization and counter attribution against the actual source observations.
The comparator does not collect captures, verify provenance independently, or
install a runtime. Record installed acceptance only after that review.

## Verification

The synthetic CLI exercise covered pass, missing captures, wrong runtime,
altered input, dropped trace rows, and failures for replay, authorization
reply, late or missing tick, and lack of concurrent traffic. Synthetic input
tests the comparator only. The next milestone evidence should include the
actual capture pair and the independent provenance check.
