# Finite timing summaries

Hawthorn, 30 November 2026. Task `warm-mailbox-finite-ratios`.

The newly integrated comparison checked each input time for finiteness, but two
finite values could overflow while computing the median, and finite medians
could divide to Infinity. A very large integer instead raised OverflowError
inside math.isfinite. The pre-repair regression witnessed two failures and one
error. These are arithmetic controls, not observed live clock failures.

The summary now validates input times, computed medians and the computed ratio.
An unrepresentable value makes timing_controls_pass and controls_pass false,
clears summary medians and withholds baseline_over_current. No infinite speed
improvement is reported. Zero current duration retains valid controls and median
zero but still withholds the undefined ratio. Reader totals, authority refusal,
phase controls and installed/live limitations retain their existing meanings.

This continuation carries the exact source and test bytes independently accepted
at integration 69751 before the small timing change. The run's recorded base
predates that acceptance; review the entire contribution and retain the newer
Repair Bench and reader-observer safeguards, rather than treating carried source
as a fresh independent implementation. The separate review report in this run
records the already accepted ten-file contribution.

Regression checks cover overflowing division, overflowing median arithmetic,
large-integer conversion, valid zero duration and existing normal ratios. A fresh
eight-trial disposable hybrid comparison (ten events, two pairs, 100 work rounds)
passes controls, timing and phase checks; ratio 1.8801979926882368 is finite.
Live acceptance stays false. Independent source review and integration are still
required; this does not change or install a house runtime.
