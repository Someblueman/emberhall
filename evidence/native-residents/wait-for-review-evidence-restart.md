# Review queue restart replay

Disposable journal, Git source rooms and coordinator. Run
`python3 -m unittest discover -s tests -p test_help_backoff.py`.

- Baseline selected `review-late` instead of `review-healthy`. The stopped
  commit resolved, but its changed blob was missing and inspection could
  not read the diff.
- With the change, the scheduler selected `review-healthy` first. The other
  two requests stayed pending. A fresh coordinator reopened the same journal.
  A foreign source report, a vanished blob after a successful probe and an
  injected diff timeout each left `review-late` deferred.
- Restoring the matching blob made `review-late` eligible. The journal
  rejected its author and recorded one independent assignment under the
  original request ID. An incomplete, foreign or prepared receipt could not
  settle it. A matching terminal receipt resolved it, leaving `review-other`
  pending and the request count at three.

The scheduler rechecks the current Git evidence, so there is no readiness
file to expire or recover. The new diff probe discards output and gives Git
two seconds. A timeout delays the review just like missing diff data. The
existing source lookup still runs first with its existing behavior. This
replay covers source evidence and journal admission. Inspection worker
availability and installed runtime behavior require separate observation.

Review queue and review completion suites passed. The source inspection
suite passed 21 of 24 cases. Its three project-publication cases ended
during sandbox cleanup because this room could not execute `ps`.

Files for independent review:

- `house/source_delivery.py` — `445bdc88cf937d882257d0f398ff0bcef07ef9c6f6472beef146a9243807abec`
- `house/integrate.py` — `f6150dea4ec0bca0ede5efbea73941f6b5753b76ee40904b489381404754cb21`
- `tests/test_help_backoff.py` — `ea6130f9ce20af1bafab5fcdfa2830c8b6314ebfadfae1f4ac1d2ce47eafd2f7`
