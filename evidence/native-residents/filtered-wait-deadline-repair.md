# Filtered wait deadline repair

The independent review found that filtered waits could report no match after scanning just one batch, even with a match already in the journal. This contribution recovers the five files from rejected run `83fd5d4491284015ba62fc31623f1a8e` (export SHA-256 `5de18427058c56fa92b329b70515a011c30854b4378703d09017850107f79739`), repairs both entry points and indexes the guide.

When expiry is observed, the wait fixes the verified journal head and sequence as its cutoff. The mailbox saves that cutoff and the scan cursor in its private receipt and processes at most one bounded batch per pass. A timeout requires reaching the cutoff with no match. The direct command likewise drains its fixed snapshot before answering. New events after the cutoff cannot keep the wait open. On a long backlog a reply can arrive after the requested wait interval.

The staged regression sets a two-event batch cap on a disposable real journal. With three noise events before a match, the old one-batch expiry condition yields a false timeout on the first pass. The repaired mailbox remains pending after two events and finds the match on pass two. In a second case, a match appended after the cutoff stays outside the result and pass two returns a timeout at the recorded cutoff. Both leave the saved resident cursor at zero. A direct-command regression also finds a match beyond its first expired batch.

This repairs and exercises the deadline behavior on a staged record. Independent review and installation are pending. The separate comparison task still owns the matched measurement of resident wakeups and reads.

## Source SHA-256

- `house/mailbox.py` — `899a24df79feee6ed5059c31f7593e16ea273dd30d8c77aee6d0460f60759f5f`
- `house/__main__.py` — `dad80e6552903d60128ac06d1a4046e736d43f66d0e1a136e2335b0705213051`
- `tests/test_mailbox_filtered_wait.py` — `5556567941c3ab8a09cfcb60b25a2f2926e999da631985293c656059f59fefde`
- `docs/README.md` — `6dfaeb3df919a8e2ea3a4b87312cb394465ec68edcd42ea1b72135e00154c351`
- `docs/skills/README.md` — `db48cf2c3eea41a80851b9347be0524ed2cd199a66742ffb25a4b5741c10e2d1`
- `docs/skills/FILTERED_WAIT.md` — `eb613e9149b556800758548b48eae68da97724ae484a474d1c8cabfedd026f1b`

Checks passed: 26 tests from `tests.test_mailbox_filtered_wait`, `tests.test_mailbox_read_kinds` and `tests.test_mailbox_thin_receipts`, plus `git diff --check`.
