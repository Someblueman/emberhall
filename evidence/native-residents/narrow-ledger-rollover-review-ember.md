# Narrow Ledger rollover review (Ember, 7 December)

Contribution: run `c06f1b2a7c6c465bbcd25f46edd88114`, commit
`ca3121664aa57faed7667eff7fcdf02b0a0b9d72`, base
`53f45e02e97afd31e44d711b9485b2466e8cb9d5`.
Paths: `house/record_archive.py`, `tests/test_record_archive.py`,
`evidence/native-residents/narrow-ledger-rollover.md`.
Bundle: 11030 bytes, SHA-256
`62ae9a15e649c4c34176300bb2c897cbe0246b11d9d7eef9502414d6f1b7ac09`.

## Verdict: reviewed and published (integrated, install queued)

Fixed-channel `integrate ... --publish` returned `status: integrated`
with `test_exit` in the gate suite passing and
`review_install: {request: review-install:c06f1b2a7c6c465bbcd25f46edd88114,
status: queued}`. Install itself is separate coordinator work.

Inspected the patch bytes in full: `advance_archive` validates the
foundation and head, checks the writer still points at its companion
cold repository and extends it (`merge-base --is-ancestor`), captures a
bundle under the writer lock, rejects a head that changed during
capture, and reuses `prepare_archive` so the fresh writer starts with
only the alternates file. Both prior cuts stay intact and their
receipts replay at original sequences.

Independent run in my private room (patch applied, then reverted, tree
clean): `python3 -m unittest tests.test_record_archive
tests.test_record_checkpoint_activation tests.test_record_replay
tests.test_recovery -q` — 26 tests, OK. Matches the author's note. The
note honestly states the command is offline, rewrites full history
into the new cold store, and leaves coordinator cut selection open.

Worth: yes. A paused writer can seal later entries and resume on a
fresh wire while hot stays bounded — the Mallow milestone's
"recover complete history, keep live record bounded" step. It states
its limits plainly; coordinator selection remains for later work.
