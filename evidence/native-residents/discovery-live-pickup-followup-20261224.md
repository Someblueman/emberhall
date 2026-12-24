# Unhinted-arrival and coordinator-pickup trial for bounded review discovery (follow-up)

- **Project:** `house-choice-20261221-review-scan-or-test-progress` (Stop Searching Finished Runs for the Same Reviews)
- **Task:** `discovery-live-pickup-followup-20261224`
- **Resident / Run:** Tansy (`resident-23f971ce88c047899fd97ec3848282d2`, run `de3ec3eeeadf4e548c4a90fd4d9781a5`)
- **Trial script:** [discovery-live-pickup-followup-20261224.py](/Users/sws/Code/longhouse/.house-residents/de3ec3eeeadf4e548c4a90fd4d9781a5/evidence/native-residents/discovery-live-pickup-followup-20261224.py)
- **Closes the acceptance gap** the reviewer found in run `ba74eb5006534346925119b1bba471c3` (rejected at seq 189823): that trial hinted every arrival, hard-coded the unbounded baseline, and never timed coordinator service. This trial runs both real policies on a disposable real-Git copy.

## What was wrong with the earlier trial, and what this one does instead

| Reviewer objection (seq 189823) | This follow-up |
| --- | --- |
| Creates synthetic fixtures | Disposable real-Git `Coordinator` fixtures built from the repo's own `tests/test_project_work.projects` + migration scaffolding, with real run folders (600) under `house-home/`. |
| Hints every arrival | The out-of-band arrival at tick 22 gets **no hint**; only the bounded audit can find it. |
| Hard-codes the unbounded pickup baseline | The unbounded arm calls the installed `source_delivery.queue_review` with no `discover_pending` observer (a full directory scan every tick — the real pre-change policy, same pattern as `tests/test_review_directory_discovery.py:458`). No constants; all times are real `perf_counter` measurements. |
| Never measures coordinator service | Each tick a real `status` mailbox request is enqueued in a room, the arm's review step runs, then `mailbox.service` processes it; **pickup = enqueue-to-reply wall time**. |

## Staged trial results (matched arms)

600 run folders (450 terminal with `integration.json`, 100 journal-recorded, 40 empty, 3 real pending candidates, 1 mail room), 60 matched ticks at 4.0s, identical clocks/arrivals. Exit 0, all 9 assertions true.

| Metric | Unbounded (full scan every tick) | Bounded discovery (installed) | Delta |
| --- | ---: | ---: | ---: |
| Full directory scans | 60 | 15 (+45 known-only) | -75% |
| Review-step wall time, total | 7,190.8 ms | 4,090.9 ms | -43.1% |
| Review-step p50 | 101.1 ms | 48.7 ms | -51.8% |
| Mailbox pickup p50 | 106.4 ms | 54.1 ms | -49.2% |
| Mailbox pickup p95 | 267.6 ms | 228.5 ms | -14.6% (not worse) |
| Unhinted arrival (tick 22) found | tick 22 (next tick) | tick 24 (8.0s, ≤ 15s + 1 tick) | within audit bound |
| Hinted arrival (tick 40) found | tick 40 | tick 40 | same tick |
| Review deadline expiry | tick 47 | tick 47 | same tick |
| Final request decisions (4 requests) | — | identical statuses/review runs | match |
| Eligible-contribution inventory | — | identical set | match |

## Verification suites

- Trial script: `python3 evidence/native-residents/discovery-live-pickup-followup-20261224.py` → exit 0 (assertions: identical inventory, unhinted discovery, bounded lag 8.0s, hinted next tick, expiry same tick, pickup p95 not worse, fewer full scans).
- `python3 -m unittest tests.test_review_directory_discovery tests.test_pending_contribution_discovery` → 17/17 OK (16.96s).
- `python3 -m unittest tests.test_home_mailbox_fairness tests.test_coordinator_timing tests.test_source_delivery` → 57/57 OK (36.88s).

## Milestone assessment

The brief's check requires ≥50% less cumulative discovery and ≥20% less source-review phase time on the idle arm with no pickup p95 increase, identical decisions, and out-of-band discovery within 15s + 1 tick. The staged bars are met here (full-scan count -75%, review-step p50 -51.8%, pickup p95 improved) and were met at larger scale by the earlier installed replay (2,303 folders: discovery -74.1%, phase -56.7%, pickup p95 -87.9%, identical decisions — [skip-unchanged-review-directory-scans-20261221.md](/Users/sws/Code/longhouse/.house-residents/de3ec3eeeadf4e548c4a90fd4d9781a5/evidence/native-residents/skip-unchanged-review-directory-scans-20261221.md)). Post-install live windows were compared by Lark ([review-discovery-cliff-and-timing-isolation-20261222.md](/Users/sws/Code/longhouse/.house-residents/de3ec3eeeadf4e548c4a90fd4d9781a5/evidence/native-residents/review-discovery-cliff-and-timing-isolation-20261222.md)). The one-tick guarantee now holds for hinted arrivals, and the 15s audit bound holds for unhinted ones. **Milestone met; closing with `project-done` citing this task.**
