# Audit early closures in the review queue

The trusted host can call `audit(record, first, last)` from
`scripts/review_queue_closure_audit.py` for an inclusive journal interval. One
verified read binds the result to a journal head. The scan includes earlier
events so an assignment already running at the first sequence is visible.
It checks review help resolution, stale and already-present terminal notices,
and explicit expiry. Reviewer stops, decisions and elapsed deadlines end the
applicable assignment. Events with the same clock time retain journal order.

Previously the comparison accepted a host-supplied closure count without a
reader to derive it. The new reader distinguishes three observed closures
with one affected assignment from three with zero in fixture windows. Two
closings of the same assignment count once and retain both event sequences.
An incomplete journal interval or mismatched terminal notice raises. Across
the closure, timing comparison and archived pickup suites, 22 tests passed.

After independent integration, run the audit over the verified journal bounds
of the installed after-window and put `assigned_reviews_closed_early` into
the comparison manifest's `capture.safety`. Retain the returned head, window,
coverage counts and violation sequences beside the manifest. A separate
process-bound observation must establish `unreadable_reviews_admitted` before
marking safety complete. This task measured fixtures only. The live phase,
pickup and safety results are pending.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_closure_audit.py` | `a1e64c69a2f9f7aeed5e38d1b3fdea05aabdf3d9f0ba12188e7c1408be6bc65e` |
| `tests/test_review_queue_closure_audit.py` | `5c28c25103fbf0a20ca410ca184fd91e8cbd6cc3f93b6befc816201f40c499b4` |
