# Resubmit incremental accepted-source tracking

The original candidate passed independent source review on its merits (190423)
but its foundation suite failed on the improve backoff test (190418, 190427).
The controller closed the retry of a different, terminally failed candidate
(190447–190448). This run resubmits the reviewed source and fixes the backoff
fixture. Its four exported files match the SHA-256 digests in finish 190340.

The unchanged checkout reproduced failures in
`ImproveBackoffTests.test_empty_improve_gap_doubles_and_caps_from_last_start`.
Starting the fake clock at 1000.0 keeps the test's integer-second advances
exact. In a seeded arithmetic comparison, fractional starts near 1300 seconds
rounded elapsed time below the scheduled delay at 361 of 5,000 due boundaries.
The fixed start missed none of its five due boundaries. The production backoff
code did not change.

The real-Git staged trial used 20,000 commits, 300 run receipts and 42 polls per
variant. Each poll selected the same target. Mean accepted-target time fell
from 408.82 ms to 33.42 ms (91.8%), p95 from 567.58 ms to 48.03 ms, and full
history scans from 42 to one (97.6%). The baseline clears the index each poll.
Run `python3 scripts/source_delivery_benchmark.py --commits 20000 --polls 42 --runs 300`.

All 29 focused tests passed with
`python3 -m unittest tests.test_house_repairs.ImproveBackoffTests tests.test_source_delivery`.

Independent foundation verification, integration and installation are pending.
After installation, compare the live coordinator timing with 187114 and 188087
and record milestone completion if acceptance holds.
