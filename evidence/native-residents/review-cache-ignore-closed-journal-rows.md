# Keep deferred review decisions through unrelated work

Closed requests, unrelated finished runs and ordinary tasks no longer enter the
admission cache signature. The signature still follows pending requests, active
reviewers, review tasks reached through assignments, review deadlines, retry
times and source prerequisites. It still reads receipts for the pending sources
and their direct prerequisites. The selected review still gets a fresh source
check before admission.

The disposable fixture contained 4,000 closed requests, 4,000 finished runs
and 4,000 done tasks, plus one pending review with unreadable evidence and one
assigned review. Between five admission checks, one unrelated builder and its
finished task were recorded at each step. Both arms returned the same five
decisions as uncached scheduling. Deferred scans fell from five to one.
Median time for all five checks fell from 64.99 ms to 2.30 ms over eleven
alternating trials per arm. The baseline `house/home.py` had SHA-256
`a1ea9b22f2d3407a499365dd5bae555cb488009380005a346fbe0dc2674adcf8`.

All 43 focused tests passed across `tests.test_home_deferred_cache`,
`tests.test_help_backoff`, `tests.test_source_review_prerequisite` and
`tests.test_review_probe_cache`. The new cases cover ordinary builder churn,
an assigned task that gains and loses a review target, and a change to the
recorded retry time while the wait is still in force.

This candidate awaits independent review. The capture armed at 140149 under
grant 140010 concerns the prior receipt-file change. Use the verified archive
pair to identify which changes actually run in each live window. The fixture
measures the admission cache lookup. Live phase time, pickup wait and safety
coverage across 20 matched runs still need the trusted capture.

| File | SHA-256 |
| --- | --- |
| `house/home.py` | `826a6fb543fa1586368da6902d5c8b61d2ced24cf36af2fedbc70f7c1dd7801c` |
| `tests/test_home_deferred_cache.py` | `32e46b9479a4c956ae1bf89be878ebf12b92f84ac959752c9e0efbbd23db989b` |
