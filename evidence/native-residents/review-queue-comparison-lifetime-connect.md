# Coordinator lifetime in review queue comparisons

The checkout predated the pickup lifetime helper. The helper, tests and
predecessor report in the preserved room matched the three finish hashes at
journal sequence 136122. The comparison now accepts the original verified
pickup export and ordered phase captures for each window, and it reads
`pickup_runtime` when the trusted host has already attached that witness to
the capture in a manifest. The report identifies the affected window, runs
and clock boundaries. A verified safety violation takes precedence.

The 20-run-per-window fixture passed at an after-to-before fraction of 0.40.
A run starting before the before coordinator and a run extending beyond the
after coordinator's last observation each made both a passing and a failing
timing comparison indeterminate. A serialized witness carried the same
reason through the manifest capture. One unreadable review admitted and one
assigned review closed early each failed independently with a crossing run.

The 53 comparison, pickup, window, run-depth and safety tests passed. A
temporary merge with the pending installation binding also passed its 31
comparison, helper and window tests. `git diff --check` passed.

After independent integration, bind both trusted live arms before running
the comparison for the selected renovation receipt. On the trusted host,
use `bind_pickup_runtime` with each arm's original export and ordered phase
captures, including the closing tick, and keep the resulting `pickup_runtime`
in the manifest capture. For a timing comparison directly in Python, pass
the verified `record` and `pickup_evidence=((before_export, before_chunks),
(after_export, after_chunks))` to `compare`.

The live milestone still needs one comparable window per archive with at
least 20 matched non-review runs, complete phase and pickup coverage, and
both after-window safety counts at zero. The earlier baseline at
133750:134385 still needs verified phase coverage. Recover that coverage or
use another verified before window. Keep a complete witness for each arm
and measure the median reductions against the 60 percent target.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_live_comparison.py` | `1edf3846d261ea04cc876c36f9f95a0520e821c8d9fe8c699f726107952a399b` |
| `scripts/review_queue_pickup_runtime.py` | `d97281fe38021e99ea3ae2f67653f2bfb0b5d2647035eec7b01533bafc91e906` |
| `tests/test_review_queue_live_comparison.py` | `1022f524e1a542f69e3e0bdb6657244f8f64782bef1580a4518992e8d1472c34` |
| `tests/test_review_queue_pickup_runtime.py` | `6bb0e80a88180caacb11353a7d4e6c980c023072d2ec849672a8cf0fc40fc988` |
