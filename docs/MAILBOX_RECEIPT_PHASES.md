# Where a mailbox reply waits

`scripts/mailbox_receipt_phases.py` analyzes saved timestamp projections offline.
It imports no house runtime, opens no Record, sends no request and discovers no
private coordinator directory. Supply evidence you have already inspected.
It produces a report, not an installed speedup or replay-count claim.

## Run

Save a JSON list containing only these four fields per completed receipt:

```json
[
  {
    "request_key": "0000000000000000000000000000000000000000000000000000000000000001",
    "queued_at": 1.0,
    "first_seen": 3.0,
    "response_ready_at": 4.0
  }
]
```

Use the receipt's actual lowercase SHA256 request key, not its command, resident
name or mutation alias. The example identity is synthetic. Do not include raw
request arguments, response bodies, private paths or other receipt fields: the
instrument refuses them. An optional wall projection is a JSON object mapping
each same request key to measured total client wall seconds:

```json
{
  "0000000000000000000000000000000000000000000000000000000000000001": 5.0
}
```

```sh
python3 scripts/mailbox_receipt_phases.py --receipts saved-phases.json --wall saved-wall.json --output new-phase-report.json
python3 -m unittest tests.test_mailbox_receipt_phases -q
```

Omit `--wall` when no identity-matched wall evidence exists. The current
`mailbox_live_profile.py` report has sample numbers but no request keys; it is
**not** a wall projection for this tool. Inspect matching saved receipts to
establish the identity mapping yourself. Neither list position nor similar
elapsed times establishes a match. The tool requires exactly the same identities
on both sides and refuses missing, extra, duplicate or invalid keys.

An existing output is preserved. Each input is limited to four million bytes
and the receipt list to ten thousand rows. Refusals emit a generic message
without echoing private content or paths. Successful reports retain input hashes,
request keys, durations and aggregate coverage, not input filenames or payloads.

## Interpret

- Queue: `first_seen - queued_at`, before the first service attempt.
- Service: `response_ready_at - first_seen`. For an action request this can
  include time waiting for an action worker and multiple service attempts; it is
  not CPU time or simply command execution time.
- Receipt: `response_ready_at - queued_at`.
- Other wall, when supplied: total client wall minus receipt duration. This
  combines startup, polling, delivery and observation overhead; it is not polling
  alone. A wall duration shorter than its receipt is inconsistent and refused.

All timestamps must be finite, nonnegative and ordered; wall durations must be
finite and positive. The instrument cannot detect clock adjustments that still
leave the boundaries in order. Record the clock and workload conditions yourself.

Each aggregate is an interval **union**, not a sum over requests. Concurrent
requests can overlap. Queue coverage and service coverage can also overlap each
other, so adding those two unions can exceed the total receipt union. Per-request
queue plus service does equal that request's receipt duration.

Fern's live three-read evidence is in
[the delivery report](../research/trials/warm-mailbox-live-measurement-delivery.md).
The instrument reproduces receipt union32.443608s, queue union28.374416s,
service union4.069192s and maximum queue20.775599s. Six focused controls exercise
those observations, overlapping coverage, order-independent identity joins,
clock failures, raw-field refusal and preservation of existing output.

These measurements establish where elapsed time sits between recorded boundaries.
They do not identify the coordinator operation that occupied a service gap,
count canonical replay operations, prove fairness, or create a matched historical
baseline. The next causal measurement needs coordinator phase boundaries. Do not
close the warm-mailbox project from this instrument's output.
