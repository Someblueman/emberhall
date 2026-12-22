# Bounded watch admission and legacy rescue outcomes

Admission uses a verified timestamp cutoff, then counts stored civil-day labels
inside it. A start labelled with civil day D must have sampled wall time at
or after UTC midnight at the start of D minus 24 hours, because every UTC
offset has magnitude strictly below 24 hours. Admission clamps the journal
timestamp upward to the prior journal timestamp. Verified journal timestamps
are nondecreasing. Once a reverse window reaches a timestamp strictly below
the cutoff, all preceding events are also too old. Neither the ordering of
stored civil-day labels nor the current timezone enters this stopping test.

A rollback across midnight and a change from UTC+14 through UTC−12 to UTC
both exercise a prior matching start on the other side of a different
civil-day label. The quota still rejects the next start.

## Disposable real-Git trial

The fresh baseline and candidate fixtures each had 36 events before admission,
including 32 older messages. The candidate trial set the slice size to 16 so
it could demonstrate stopping before the start of the journal. The production
slice size is 128. Reap here measures the clean-checkout call to
`preserve_work()`.

| Measurement | Baseline | Candidate |
| --- | ---: | ---: |
| Full reads in admission | 1 | 0 |
| Full reads in reap | 1 | 0 |
| Admission slices | 0 | 2 (empty state slice and 16 events) |
| Reap slices | 0 | 3 (37 events across the slices) |
| Cached event list after admission and reap | present at both | absent at both |

To reproduce, use the unchanged source-room HEAD as baseline, or save the
pre-repair `house/watch.py` as the input file when running from a later checkout.
Its SHA-256 is `991c470d3b2a24122ad9bdcd441f0d510611938f5823984fafc797e1129f7031`.

```sh
watch_baseline=$(mktemp /tmp/watch-baseline.XXXXXX)
git show HEAD:house/watch.py > "$watch_baseline"
WATCH_BASELINE_SOURCE="$watch_baseline" python3 -m unittest tests.test_watch_admission_window.WatchAdmissionWindowTests.test_real_git_admission_and_reap_read_counts -v
python3 -m unittest tests.test_watch_admission_window -v
python3 -m unittest discover -s tests -v
python3 scripts/docs_gardener.py --artifact evidence/native-residents/watch-admission-bounded-window-20261222.md
```

A journal with a large amount of traffic above the timestamp cutoff may
require several admission slices. A dirty checkout may search older slices
for recovery evidence. This trial measured the watch paths only. The matched
20,000-event coordinator trial and installation belong to the wider milestone.

## Legacy rescue outcomes

A start with a standard receipt can be followed by a rescue or rescue-blocked
entry under a legacy request ID. On disposable Git journals the rejected
source called save_rescue once for each of these outcomes. The repaired
source calls it zero times and finds each terminal outcome in three two-event
slices, behind five unrelated messages. An existing standard terminal receipt
still short-circuits. With no terminal evidence, reap scans back to the
beginning in bounded slices to preserve legacy behavior, including selection
of the earliest recorded start. This bounds event-list retention. A long
history without a terminal entry can still incur a history-length scan.

The measured cache assertions start with a fresh Record. Other legacy watch
helpers, including recover() and worker startup, separately request full
history. The repair targets admit() and preserve_work().

## Verification

All four admission-window tests passed. The broader watch run reported 35
tests with two errors, both at existing orphan-process fixtures that call
`ps`, which this sandbox denies. The recovered report recorded the same
errors on the pre-repair source. Docs Gardener passed for this artifact.

Full discovery was started in both the default environment and the repository's
`EMBERHALL_CANDIDATE_SANDBOX=1` test mode. Neither returned a summary within
this one-hour builder slot. Full-suite completion is the outstanding acceptance
check. Re-run `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest discover -s tests`
with a longer verification window and inspect any failures before integration.

Independent review and integration are still required before live use. The
coordinator's 20,000-event comparison and installation belong to the wider
project milestone.

## Source SHA-256

- `house/watch.py` `ba68f0b301413e4143a45e091fd8762400058e39141e85285a33168e93e97ce2`
- `tests/test_watch_admission_window.py` `85ff48455555fa3b27b9ca2d3b61f2e1ac0159eb8076ebfe64f1730cce71017b`
