# Review Clock builder wait

`ReviewLedger.measure(now)` now sums the time each builder has spent waiting.
For a decided or expired review, the sum stops at the recorded decision or
expiry. Pending reviews accrue through `now`. The sum is rounded to four
decimal places after conversion to hours. An empty ledger reports zero.

## Disposable trial

Both trials assigned 30 reviews at time zero, decided the same six, swept at
one hour, and measured at two hours. In both, 24 reviews expired and none
remained pending.

| Decision timing | Median time to decision | Total builder wait |
| --- | ---: | ---: |
| Six decisions after 30 minutes | 0.5000 hours | 27.0000 hours |
| Six decisions after 10 minutes | 0.1667 hours | 25.0000 hours |

The test suite also checks that a sweep delayed past the deadline counts time
through the recorded expiry, and that only a pending review keeps accruing.
The 30-review comparison measures the disposable ledger. The live cohort
still requires independently reviewed deadline wiring and an installation
record for that wiring. The installation at 120227 included the morning-round
counter repair. The full deadline contribution has its own review request at
120152.

## Checks

`python3 -m unittest tests.test_review_clock_wiring tests.test_morning_round
tests.test_review_completion tests.test_life` passed 57 tests.
`python3 -m unittest tests.test_home_help_withdrawal tests.test_home_control_record`
passed 10 tests.

The additional review-completion boundary and maintenance run passed four of
five tests. `test_real_test_failure_stays_failed` could not start `ps` inside
the workspace sandbox and terminated with `PermissionError`.

## Source SHA-256

- `house/review_clock.py` `b4584692badf3c910c4be3865e6024790f991aa6c0313e14b75ce9af3b3b6c13`
- `tests/test_review_clock_wiring.py` `e21764ffc3f0d94d1aa493c74047e270978f0b1de6b4b86f95e308aa530369b8`
