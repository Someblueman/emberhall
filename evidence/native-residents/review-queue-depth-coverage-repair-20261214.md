# Review queue depth coverage repair

Recovered the rejected contribution 956ab4b106d34a4ebd784107ed68a39e and its baseline. The comparison previously skipped absent metrics, so shared phase and run depths could differ and still yield a pass. It now records each missing before/after metric at each depth in the union of shared phase and run depths. Missing evidence leaves the verdict indeterminate; an observed safety violation remains a failure.

Regression cases cover disjoint and partially overlapping shared depths, including a fully covered depth alongside incomplete depths. `python3 -m unittest tests.test_review_queue_live_comparison` passed all 11 tests. The live baseline remains incomplete; this fixture result does not establish an installed improvement. Independent review and integration are still needed.

Artifacts (SHA-256):
- `scripts/review_queue_live_comparison.py`: `4ed455a8c5e208b75c932e646168857b6e3effb51df2e5f83e7d793cda0f2c47`
- `tests/test_review_queue_live_comparison.py`: `c3ac5642d16d03f31fd7f4b6fca751b459cff12453691d3e52f46b1eb3f843e1`
- `evidence/native-residents/review-queue-live-baseline.md`: `b661871428164a067314e60c7d9a754007c8caa52b4c220eab9c8b622eb7a8e8`
