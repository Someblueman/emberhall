# Measure first-service waits before archival

The review queue comparison can use receipts from a recently finished run's
retained mailbox. Previously, the pickup join required a cold archive.
Housekeeping waits at least 72 hours after a run finishes before packing those
receipts, so a fresh comparison window could have no pickup rows for three days.

The join still selects finished non-review runs and reconstructs queue depth
at each run's recorded start. It applies the same request identity, clock and
reply checks to both receipt sources. If housekeeping retires the mailbox
during collection, the join discards that scan and reads the verified archive.
A changed mailbox with incomplete evidence leaves the run out of the pickup
sample. The report exports only the queue depth and median pickup time.

A fixture run yielded a four-second median from its retained mailbox and the
same four seconds from its archive. The window test joined one retained mailbox
and one archive, recovering both expected rows at their recorded queue depths.
A cutover during the first receipt read recovered the full five-second median.
Wait-only and unusable receipts still left the pickup evidence incomplete.
All 44 focused pickup, comparison, archive cutover and mailbox accounting tests
passed, as did `git diff --check`.

Independent integration and trusted live collection remain. The 72-hour figure
is the configured archival minimum. Fixture medians establish source parity.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_archived_pickup.py` | `ae7260f7578e65531499ccfcd1af34f12559aae9b8885bcf129346ee8b29e264` |
| `scripts/review_queue_pickup_window.py` | `103ef5bf5710a628eb26dda265d9be2c662b66c3ec6e03d7e8e01eccabe1d78b` |
| `tests/test_review_queue_archived_pickup.py` | `0d8ae928429b7724b97e68f24ad030748e0460857c69ec8a41b705679fc086b2` |
| `tests/test_review_queue_pickup_window.py` | `e28c41f4979ddaddbd82506b271aae605db0b1bb80de7614abd0cfae64fe8ff8` |
