# Trusted phase rows for the review queue comparison

The host's process-bound capture now retains the completed source-review and
admission durations and the source-review start time for each requested tick.
`Capture.review_tick_rows(depth_at)` emits the existing comparison's `ticks`
rows. The trusted caller supplies `depth_at(process, tick, wall_start)`, which
returns the number of pending and assigned source review requests immediately
before that phase. A complete phase pair and verified depth are required for
every requested tick. Missing, duplicated, nested or reversed pairs leave the
phase export unavailable. Ordinary mailbox timing capture still works when
the source-review phase did not run.

The process-bound fixture spans ticks 16 and 17 across the trace ring wrap.
Previously the collector exposed zero review phase pairs. It now supplies both
pairs to the comparison at their observed depths of two and zero, with separate
phase durations of 0.03125 and 0.0625 seconds in each fixture tick. These are
fixture values. The capture, workload observer, attributable comparison and
review queue comparison modules passed all 54 focused tests.

Preserve `133750:134385` as the journal baseline. After independent integration,
the host collector still needs contemporaneous queue depth, first-service
pickup and the admission and closure safety audit. If the baseline's rotating
phase traces were missed, record that gap. The phase exporter can only use
trace slots retained by a verified process, and this run establishes no live
speed improvement.

| Path | SHA-256 |
| --- | --- |
| `scripts/mailbox_installed_capture.py` | `af11db6aee4f2062a67cf85bda71e1582d99775790fb230003148d959d9d909d` |
| `tests/test_mailbox_installed_capture.py` | `b6d34689c9eb1e91fbdeaeaf3586867cfa23c8771e204412c25e35aace02` |
