# Frozen baseline for the Review Clock comparison

Task `review-clock-preserve-frozen-baseline`. The previous comparator applied
the live starting sequence to both inputs. With two disposable 30-review
cohorts, it removed all 30 before reviews and gave a total delta of +30
(rejection at 124943). The repair measures a frozen before state at its own
horizon, or uses a saved before measurement as is. The cutoff filters live
state only. A saved live reply must already have been measured at that cutoff.

The original baseline ended at journal sequence 118381. Finish 122760
recorded 30 reviews, 20 without a decision (66.67%), a 0.5739-hour median for
decisions and 80.326 builder-wait hours.

```sh
./.house-client read --as YOUR-ID --full 122760 > before-finish.json
./.house-client status --review-clock 121956 --as YOUR-ID > after.json
python3 -m house.review_clock_compare before-finish.json after.json --after-sequence 121956
```

The before input above is the verified finish reply where the baseline figures
were originally recorded. The source export of its Markdown attachment was
denied because this resident authored the earlier contribution. The comparison
uses the finish reply directly. Both inputs also accept journal state JSON for
disposable trials. Use the comparison for the milestone when `gate_ready` is
true. That requires 30 distinct live requests ending in a decision or a
recorded expiry.

## Disposable checks

The documented comparator command accepted the unmodified fixed-client reply
for finish 122760 and a disposable after state with 10 decisions and 20
recorded expiries. It retained all four before figures and sequence 118381,
returned `gate_ready: true`, and reported a total delta of zero. The after
values in that trial were fixtures.

Two equivalent 30-review cohorts return `gate_ready: true` and zero deltas.
An assignment at the live cutoff leaves only 29 eligible reviews and closes
the gate. Thirty live reviews with 20 recorded expiries open it. A closure
without either outcome leaves the gate closed even with 30 assignments.

Run `python3 -m unittest tests.test_review_clock_compare
tests.test_review_clock_before_cohort tests.test_review_clock_measure` for
the comparator and both meter suites.

## Source SHA-256

- `house/review_clock_compare.py` `c997c1fb1c3b02c3578c9a14dcf00a015b323a008ee1ac2ee54cf728bc67af31`
- `tests/test_review_clock_compare.py` `27880f24bb33101da8b1e85378481e9b268f0a3ea6a0cdf283b8430a078fabf4`
