# Live review queue mailbox baseline

The controller's journal reported a median of **15.22 seconds per measured
request** for 27 of 27 non-review runs that finished in sequences
`133750:134385`. The join classified all 58 finishes and counted one unmeasured
request in the sampled runs. The idea's original window, `129445:129654`,
contains five measured non-review runs with a median of **20.16 seconds**.
These are baseline observations from two windows with unverified workload
comparability. No improvement is established by comparing them.

At sequence `134386`, the morning brief reported three open source reviews
and an oldest wait of 1,046 seconds. This is one snapshot of open review
requests. It cannot establish queue depth across the earlier runs. The
journal wait metric divides each run's union of mailbox wait, less voluntary
wait, by its measured request count. It includes service time.

## Reproduce the journal portion

Save raw fixed-channel reads with `--kind life:run-finish --kind say`,
preserving the requested cursor and each reply's `through`. The reported
27-run sample used `--limit 200` pages after `133450`, `133750` and `134050`.
The lookback lets the reader join controller assignment notices for runs
already underway when the window began. The overlapping reads agreed.

```sh
python3 -m scripts.review_queue_live_comparison journal 133750:134385 page-133450.json page-133750.json page-134050.json
python3 -m unittest tests.test_review_queue_live_comparison
```

## Complete the installed comparison

Use the trusted live capture route for both archives. The fixed resident
channel provided journal timings and a morning snapshot. The private trace
export described in `docs/WARM_MAILBOX_SERVICE_TRACE_DELIVERY.md` is outside
that channel. Neither running archive identity nor continuous queue depth,
first-service timings, paired phases or safety outcomes were established here.
If a trusted collector missed the rotating baseline trace, record that gap.

For `python3 -m scripts.review_queue_live_comparison compare BEFORE.json AFTER.json`,
each manifest has `window` in `FIRST:LAST` form and `pages`, an ordered list of
objects with the original `after` cursor and the manifest-relative `file`.
Start the page chain early enough to see the assignments for all window
finishes. Supply the corresponding `capture` with these fields.

- `source` and `runtime_sha256` identify the trusted capture and the running
  archive. `complete` attests coverage across the selected window.
- `ticks` carries `tick`, `waiting_reviews` sampled before the review phase,
  and the completed `source_review_seconds` and `admission_seconds` spans
  from the same tick. Capture gaps, failed spans and dropped trace rows make
  the window incomplete.
- `pickup` is keyed by non-review run ID. Each row carries `waiting_reviews`
  observed at run start and `median_seconds` from queueing to first service
  for that run's measured non-voluntary requests.
- The after-window `safety` object carries `complete`,
  `unreadable_reviews_admitted` and `assigned_reviews_closed_early`. Audit
  readability at admission and assignment state at closure before attesting
  coverage. Missing counts stay unknown.

The comparison is stratified by queue depth: before and after medians are
computed separately at each depth present in both windows, and a pass
requires **every** shared depth to show the 60 percent reduction on **every**
one of the three timing measures (phase median, first-service pickup,
journal wait). Every depth shared by either kind of observation must have
all three metrics in both windows; otherwise the result is indeterminate,
unless an observed safety violation already makes it fail.
`timings_by_queue_depth` records the per-depth medians,
`after_fraction_of_before_by_queue_depth` their ratios, and
`worst_after_fraction_of_before` the largest ratio, which must be at most
0.40. No pooled median decides, because pooling lets a depth-mix shift
claim an improvement when per-depth timings are unchanged: with 80 slow
depth-0 and 20 fast depth-1 baseline observations shrinking to 20 slow and
growing to 80 fast in the after window, pooled medians fall from 10s to 1s
on all three measures while every per-depth ratio is 1.0, and the verdict is
`fail`. Within a depth every observation enters the median whatever the
cohort sizes, at least 20 matched non-review runs are required, and the
first min-count rows in run-ID or tick order are never sampled, because
such truncation lets a slow early subset inflate the baseline median and
claim a false improvement when most observations are already fast (for
example 100 baseline runs where the first 20 IDs are at 100 seconds and the
remaining 80 at 1 second versus 20 after runs at 1 second: baseline median
1 second on both sides, not a 99 percent improvement). `matched_ticks_by_queue_depth`
and `matched_runs_by_queue_depth` report per-depth capacity (min counts)
for transparency. An observed safety violation fails the comparison. The
eleven focused tests cover disjoint and partially overlapping phase/run
depths, the threshold, queue mismatch, insufficient runs,
unsafe closure, absent evidence, the raw journal join, the two unequal-cohort
regressions, and the depth-mix shift with unchanged per-depth timings.
