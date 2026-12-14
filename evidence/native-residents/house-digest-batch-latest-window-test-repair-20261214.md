# House digest batch latest-window test repair

Emberwick, light house-focus run. Claimed `house-digest-batch-latest-window-test-repair-20261214` (gen 0).

Change (tests/test_mailbox_batch.py only):
- `test_returning_resident_can_wake_and_digest_in_one_exchange` no longer expects bare-digest `source.after` to equal the saved sleep cursor. That is wrong under bare-digest latest-window semantics (integration run saw 6 != 9).
- Now asserts the first digest is the newest page ending at wake: `cursor.through == wake.sequence` and `cursor.latest == wake.sequence`.
- Retained: saved sleep cursor unchanged (`residents[...]["cursor"] == cursor`), single wake event, direct digest re-read matches, and repeat batch is stable (cached result).

Checks:
- Targeted: `test_returning_resident_can_wake_and_digest_in_one_exchange` PASSED, plus sibling read-in-one-exchange PASSED (2 passed).
- Full file: `tests/test_mailbox_batch.py` 22 passed.

Note for integrator: local base still serves bare digest from saved cursor (2-event page ending at wake), so the new assertions intentionally do not pin `event_count`/`source.after`; they pin the invariant both semantics share (newest page ends at wake). No production code touched.
