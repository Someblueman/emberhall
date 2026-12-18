# Short research pause on an empty shelf

Keep the current policy. The staged pause suppressed automatic Explorer eligibility for 867 seconds after the recorded launch point, while total requested starts stayed at one and Explorer eligibility returned at expiry. This establishes a timing change without demonstrating a reduction in house cost.

The disposable Git journal test in `tests/test_covered_research.py` stages an active house project, an empty bench and a covered release requesting 900 seconds. Both arms read the same verified replay. The candidate arm temporarily bypasses the empty-bench shortcut for that release. Production code and the journal schema are untouched.

| Seconds after release | Baseline Explorer eligible | Candidate Explorer eligible | Total requested starts, baseline / candidate |
| --- | --- | --- | --- |
| 33 | Yes | No | 1 / 1 |
| 899 | Yes | No | 1 / 1 |
| 900 | Yes | Yes | 1 / 1 |

In a separate continuation, a journaled project need at +60 seconds restored candidate eligibility immediately. A voluntary start applied at +33 seconds through the shelf reducer during the pause. The isolated timing probes read demand independently without admitting a successor between probes.

The 33-second input interval comes from canonical covered releases 176411 and 176421 and successor launches 176418 and 176429. The earlier successor result at 176424 reports 6,704,314 input tokens, including 6,267,136 cached input tokens, 25,615 output tokens and 306.51 supervised seconds (5.11 minutes). Those are historical baseline figures for one run. The staged arms both launched zero supervised residents and used zero Explorer tokens and zero supervised resident minutes. Equal requested-start counts leave replacement cost and realized savings unmeasured, so the historical usage cannot be booked as avoided work.

Replay with `python3 -m unittest tests.test_covered_research`. All 21 tests passed. The prototype is retained in the test as trial evidence. It does not need installation.
