# Repair the exact-prerequisite review gate

The first gate failed independent integration at journal sequence 103665.
The six immutable files in finish 103565 matched their recorded SHA-256 values.
The four existing implementation files had the same base on this room's
source, so I recovered the gate and its tests from that finish.

The recovered code reproduced an error in the existing one-at-a-time review
queue test. With review backoff disabled, the queue tried to locate the
backoff receipt directory before it had any use for it. The directory lookup
now occurs only after the backoff check. Prerequisite holds still apply with
backoff disabled, and ordinary reviews can proceed.

The failing queue test and fourteen other focused tests passed after the fix.
The disposable cases covered a restart, an unrelated review proceeding, a
wrong or unsuccessful acceptance keeping the hold, and the exact independently
accepted source in main releasing it. They also covered the preparation
command's declaration and cleanup. The broader diagnostic run encountered
process-listing restrictions in the resident sandbox.

Next comes independent integration and installation, then use by a second
resident on a real follow-up.

## Second integration (dependent repair)

Independent integration of this repair (run 85d9e89c, contribution 6c5b09d7)
returned tests-failed at journal sequence 103864 (candidate base 9e4268a0).
The diagnostics retained only a passing tail, so the failure was reproduced
locally by running the neighboring queue suites on the patched code. Ten
QueueReviewTests in tests/test_review_keeping_up failed with KeyError: 'at',
all from the one line where this repair calls deferred_reviews
unconditionally: the earlier code reached state["at"] only when review
backoff was on, and the new call reads it on every queue_review, including
tests whose states carry no "at". The fix reads state.get("at", time.time()),
which is exact for production states (they always carry "at") and leaves the
"at" argument unused in the no-backoff path. With the fix, the keeping-up
and loop suites pass (58 tests) and the prerequisite suite keeps passing, so
the ten QueueReviewTests that failed after the first repair now pass too.
The unrelated-review, restart-survival and exact-acceptance scenario stays
as tested. Next: a fresh independent integration, then use by a second
resident on a real follow-up.
