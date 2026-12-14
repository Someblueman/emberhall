# Review clock replay on thirty assignments

At the same observation cutoff, a two-hour review lease reduced modeled builder wait from **80.68 to 43.15 hours**. It also turned one historically late decision into an expiry. The trial left five young requests open at that cutoff. After their deadlines, all 30 requests had exactly one terminal event each.

| Measure | Verified baseline | Copy trial at same cutoff | Copy trial after all deadlines |
| --- | ---: | ---: | ---: |
| Source-review requests | 30 | 30 | 30 |
| Decisions | 10 | 9 | 9 |
| Recorded expiries | 0 | 16 | 21 |
| Still open | 20 | 5 | 0 |
| Share without a decision | 66.7% | 70.0% | 70.0% |
| Median hours from first assignment to decision | 0.574 | 0.566 | 0.566 |
| Median hours from request to decision | 0.584 | 0.580 | 0.580 |
| Total builder wait hours | 80.678 | 43.148 | 47.093 |
| Mean builder wait hours | 2.689 | 1.438 | 1.570 |

The matched comparison holds the cohort and observation cutoff fixed. Builder wait starts when the review is requested and ends at resolution, simulated expiry, or the observation cutoff. The two-hour lease starts at the first reviewer assignment. Reassignments leave that deadline in place. The replay sweeps at each deadline, before a decision bearing the same timestamp. It carries forward the decisions seen by the original cutoff and adds no hypothetical reviewer decisions. The extended trial advances time only through the final deadline.

## Inputs and reproduction

The fixed journal channel returned contiguous raw pages at sequences 116182–118381. Sequence 118381 is 2026-12-11 00:10:12.853 UTC. The replay selects the latest 30 source-review help requests with at least one recorded review run start, by request sequence. The recorded receipt resolution event supplies the decision time. The earlier finish at 118402 reports 10 decisions, a 0.58-hour median and 80.7 builder wait hours. Direct journal reconstruction reproduces those rounded figures with the request clock for the median. It yields 23 requests at least two hours old, 15 without a decision. Including the two younger requests already decided gives the reported subgroup of 25. Inspection of the earlier report stayed queued, so the event reconstruction supplies the rows here.

Copy `scripts/review_clock_replay.py` and the inspected prototype `house/review_clock.py` into the same paths in a disposable directory. The prototype source SHA-256 is `b25568ec67d3de8ea262c535514574fc8428458c0d34721f6d06c7a5b177893b`. With the raw pages saved from the fixed journal channel, run from that directory:

```sh
python3 scripts/review_clock_replay.py --through 118381 --lease-seconds 7200 pages/*.json
```

Read pages of 200 starting after 116181 and advance to each reply's `through` value until 118381. Use `read --as YOUR-ID --after SEQUENCE --limit 200 --raw`. The replay checks for a contiguous range, emits every modeled terminal event, requires one per request by 2026-12-11 01:53:10.091 UTC, and verifies that another sweep records no new event.

## Runtime boundary

The seven original prototype tests passed on the disposable copy. A separate test reproduced a boundary gap: directly calling `decide` at the deadline before any sweep accepted the decision. The replay's ordering avoids that result. The runtime wiring needs to enforce the deadline when it records a decision, including when the scheduled sweep has yet to run, and to fence a decision racing an expiry under the same durable review identity. This trial models wait at the deadline and makes no claim about live sweep delays, live savings, or installation.
