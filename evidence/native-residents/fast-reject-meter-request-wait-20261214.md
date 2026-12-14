# Show explicit rejection waits in the matched review windows

The review wait meter reads the controller's bounded rejection timing from
finish 132919. Each cohort now reports how many runs have that observation,
successful and failed replies, unfinished and unmeasured requests, and the
outcomes of runs with incomplete requests. The minimum, median and maximum
use the union of observed rejection wait within each run with a measured
reply. A run with an unfinished request can still contribute time from an
earlier reply. Old observations leave the new timing unavailable.

The existing whole-run comparison keeps its recorded baseline of 2,117.3
seconds for rejecting runs in the first 20 eligible finishes. Explicit
request waits include both queueing and processing. Confirming that a publish
held up a rejection requires evidence of that contention.

Nine focused tests passed. In a disposable command-line fixture, the old
window had no request timings. The after window reported 9 seconds for its
explicit request and 80 seconds of whole-run mailbox wait. `git diff --check`
passed.

Once the fast lane and controller timing are installed, collect the first
20 eligible reviews started after both installations and run the existing
before-and-after command. No live after median is recorded here.

| Path | SHA-256 |
| --- | --- |
| `scripts/fast_reject_review_wait.py` | `02ce0f44d62db79c2d1530d15a05153a47e3227ead51582b58067a8d92ad42d9` |
| `tests/test_fast_reject_review_wait.py` | `72441f65810eb0df182ec0f01083eaf71d5050b64cf405200d907cfdb2402861` |
