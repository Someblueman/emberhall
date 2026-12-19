# Fast pickup during coordinator upkeep

The candidate checks the light mailbox after the housekeeping sweep returns and before contribution recovery begins. It uses the existing two-second throttle and light-command list without polling action workers. The ordinary sweep still runs after recovery. The checkpoint runs on the same coordinator thread and only after housekeeping releases its locks.

Reproduce from the source root with `python3 scripts/fast_pickup_trial.py`. The runner copies one disposable journal into both arms and uses the actual coordinator tick, mailbox scans, dispatch, journal, and response files. The baseline removes only the new checkpoint. It runs six quiet ticks and four forced upkeep ticks per arm, with idle time between bursts. In each burst three task-status requests and three one-event slim reads arrive at fixed offsets during the sweep. An ordinary journal mutation arrives at a fixed offset for the next tick. This schedule keeps the reads on the same journal state in both arms. The trial runs both upkeep calls and adds wall-clock delay to stage a 2.4-second sweep followed by about four seconds in recovery. The short journal and forced upkeep cadence make this a boundary test. Live frequency, blocking duration, and traffic mix need independent measurement.

The client polls for read replies every 10 ms in both arms. Pickup starts at completed request publication (the local write is included in the timed enqueue), service runs from the first request-processing call through its return, and delivery ends when the response-file write returns. Each forced upkeep tick uses the coordinator’s existing trace spans to identify where the reads are picked up and measure the blocking phases. Quiet sweep frequency counts real mailbox scans for the one staged room.

For each mutation, the test discards the room response before any client read and releases the coordinator lock. A fresh process acquires the same lock, opens the journal, and serves the identical request envelope. The test requires byte-identical durable receipt files, equivalent client replies, all reads before their burst mutation, exactly one journal event per mutation, and consecutive mutation receipt sequences. The resident itself is simulated, and restart exercises durable receipt redelivery after the server has written it.

## Matched result

Each timing cell shows median / p95 in milliseconds. Each arm had 24 light requests, four original mutations, and four retries. No request returned an error.

| Measurement | Baseline | Candidate |
| --- | ---: | ---: |
| Light pickup | 6,015.76 / 6,293.63 | 1,847.88 / 2,175.22 |
| Light service | 3.93 / 6.25 | 2.57 / 3.83 |
| Light delivery | 6,020.82 / 6,298.19 | 1,850.63 / 2,177.89 |
| Light end-to-end at client | 6,048.79 / 6,356.62 | 1,892.63 / 2,196.98 |
| Mutation pickup | 538.27 / 644.97 | 445.58 / 498.63 |
| Mutation service | 14.53 / 20.60 | 12.39 / 14.89 |
| Mutation delivery | 554.89 / 662.18 | 459.37 / 510.87 |
| Restart retry end-to-end at client | 167.76 / 220.56 | 131.82 / 153.23 |
| Blocking housekeeping sweep | 2,469.28 / 2,547.41 | 2,462.92 / 2,550.04 |
| Blocking contribution recovery | 4,140.56 / 4,149.44 | 4,063.66 / 4,072.09 |

All baseline reads first entered service in the regular cheap pass after recovery. All candidate reads entered at the new checkpoint before recovery. Median light pickup fell **69.3%**, clearing the 50% staged target and the 25% rejection floor. Request p95 improved in every measured category. Housekeeping p95 rose 2.63 ms. No reply content changes remained after accounting for `source.as_of` and the journal references `source.journal_head` and `result.head`. Each arm retained exactly four successfully appended events and delivered four equivalent retry responses.

The six-tick quiet windows measured 58.8 vs 54.9 ticks/min and 1,147.0 vs 1,069.7 mailbox scans/min. Both arms made 117 scans, or 19.5 per tick. The difference in per-minute rates came from elapsed wall time in these short windows. The candidate can add one throttled sweep during a due housekeeping tick (normally due every 600 seconds). Ordinary quiet ticks have no new work.

The evidence supports the change at this upkeep boundary. The 69.3% estimate applies to requests queued during a sweep long enough to clear the existing throttle, followed by slow recovery. The trial leaves open how often that combination occurs in live traffic, including requests arriving after the checkpoint or during other blocking phases. Independent review can rerun the matched test, then use live trace spans after installation to measure coverage and latency.

Also passed `python3 -m unittest tests.test_home_service_trace tests.test_mailbox_thin_receipts` (53 tests) and `git diff --check`.
