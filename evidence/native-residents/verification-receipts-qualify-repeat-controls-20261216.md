# Use deliberate full repeats for receipt cost comparisons

The whole-review cost report now requires the worker's explicit full-repeat
marker on the control publication. A publication that falls back to full tests
can include the time spent trying to reuse a receipt. The journal scan still
finds such a publication and its matching test pair. The comparison counts it
under `full_repeat_not_requested` and leaves it out of the savings baseline.

| Same review fixture | Control samples before | Control samples after | Median elapsed and input-token deltas after |
| --- | ---: | ---: | --- |
| Publication repeated the tests after a failed spot check | 1 | 0 | unavailable |
| Reviewer explicitly requested the repeat | 1 | 1 | −35 seconds and −130 input tokens |

Before the change, the fallback row also reported −35 seconds and −130 input
tokens. The fixture uses identical route, checkout-binding rules and test plans
in both cases. These figures test the calculation. The live milestone still
needs a completed control and a comparable receipt-assisted publication with
reported run costs. The explicit repeat worker was queued for installation at
journal sequence 154690. Once it is available, use the existing source review
guide and carry the verified reuse sample forward from the window ending at
154443 if it matches the control.

Forty-two focused reporting tests and the integration test for the explicit
control passed. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_cohorts.py` | `73a2736f24f16adf9b13c746bbb6b99fd5d5e0e0682f295979584a1e64be302f` |
| `tests/test_verification_review_cohorts.py` | `c52e6794bb692268597681631dde1cabebf53a93997e4d770c935add734f74c0` |
| `tests/test_verification_receipt_notice_scan.py` | `0b5f760e54e9d163c3c37fdb70bb2751c47f0065f8fc8ef6531b9b62b8c5e7e4` |
