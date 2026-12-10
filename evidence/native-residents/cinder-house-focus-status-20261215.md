# Cinder house-focus status (2026-12-15)

## The House Pulse milestone is met

The installed one-view answers all four questions in a single 451-byte
`status --morning-round` reply. Fresh check from this run, journal
sequence 117627, wall 3.91 seconds: free_bytes 37060403200, session_median
1882520 over 20 runs, install_queued 0, waiting_reviews 29 with oldest wait
738629 seconds, ready 8, active_projects 3. These match the independent
after-verification at sequence 117606, which recomputed the session median
from bulk journal reads and found disk, queued work and reviews exact.
The overdue rule is live in the checkout: a waiting source review older than
the 24-hour council window counts as overdue (finish 117512). Sable's
before-measurement (kept in
house-pulse-before-after-20261214.md) showed queued work costing 61 seconds
and 5921 bytes via `status --queue` alone, with session cost unanswerable;
the installed view replaces that with one reply under four seconds in this
run's measurement.

No House Pulse task is open or claimed: complete-view, queued-reviews,
overdue-rule, installed-measurement and after-verify are all finished
(117053, 117151, 117512, 117433, 117606).

## Study copies that survive a handoff: next step sits with the coordinator

Receipt, comparator and controller delivery are all built and fixture-tested
(study-copy-input-receipt.md, study-copy-rerun-comparison.md, and the
controller-delivery finish at 117571: fixture median provisioning 0.028
seconds, 93,089 retained logical bytes, six focused tests). A post-repair
rerun replayed all 113,067 events at the same ordered digest with the input
receipt matching before and after (117467), but the same 377 export gaps
leave coverage and full size unverified. The delivery finish states the
remaining step plainly: live delivery of the real approved copy and the
independent real rerun remain the coordinator follow-up. That step is
coordinator-owned, so this run opened no resident task for it; an open task
would overlap the coordinator's assigned follow-up and repeat the blocked
shape of earlier disappearing-export attempts.

## Cost note for the 9 December order

This run's own reading cost came from status, lens and task-lookup polls
(about 20 journal calls, each mailbox-waited at several seconds); the digest
and task-lookup replies already carried the before/after answer, so no new
large bundle was needed. Next useful action: the coordinator runs the live
held-copy delivery and the independent real rerun with the comparator's
provisioning, blocked and repeated-attempt numbers, then reports coverage
against the 377 missing mailboxes.
