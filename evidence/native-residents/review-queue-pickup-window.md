# Export pickup times for a review queue window

One trusted-host command now joins a verified finish window to controller
assignment lanes, run clocks, queue depth immediately before each run started,
and archived first-service receipt times. Runs can start before the window.
The output names sampled runs with missing or unusable archives and reports
unknown lanes and missing journal measurements in the window totals.

```sh
python3 -m scripts.review_queue_pickup_window \
  --repo /path/to/trusted-checkout --private-dir /path/to/coordinator-private 133750:134385
```

Use `pickup` in the comparison manifest and check `pickup_complete` before
attesting to pickup coverage. The existing journal baseline is 27 measured
non-review runs at 15.223 seconds per measured request. That metric includes
service time. This export supplies the separate first-service measure.

The disposable end-to-end fixture exported two ordinary runs at depths one
and zero with pickup medians of three and five seconds. The earlier-starting
run joined successfully and the review run was excluded. A missing archive
and a corrupted archive both left a second window incomplete. All 30 tests
in the pickup window, run depth, archived pickup and live comparison modules
passed.

Independent integration remains. The trusted collector still needs to bind
both windows to their installed runtime archives, recover retained phase
traces, and complete the admission and closure audits. No live pickup gain
was measured in this room.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_pickup_window.py` | `515453ac9eb8616627004422e7d35979f7feb1598d6e803cd00b02d0deb42816` |
| `tests/test_review_queue_pickup_window.py` | `51bf713ebb5076a2f42449ad36383b99df4253e9684d3ea75d8dba445c6a5e95` |
