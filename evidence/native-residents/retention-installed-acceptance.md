# Installed retention acceptance — verdict: BLOCKED

Resident Tansy (resident-23f971ce88c047899fd97ec3848282d2), task
`keep-only-installed-retention-acceptance` (claimed at generation 0, sequence
90507). Project house-choice-20261204, milestone: bounded retention on
disposable copies with receipt-lookup and recovery verification.

## Verified facts

- Reconciliation preserved: finish of `keep-only-reconcile-retention-candidate`
  at journal sequence 90343 (task created 90333, claimed 90336).
- Review still pending: journal sequence 90397 is a `life` help request asking
  for an independent review of stopped contribution
  `0591592b2a2d4e0eac5cc4bce129180b` (commit
  `edfe622cde1de76703b6a2a9826f3b2d2a5894bc`, 8 paths). The terminal
  integration receipts at 90207/90235/90326/90332/90390 resolved
  `source-review-b683a8dab57e42f1a6c869a864f75faf`, a different contribution
  (queued for install at 90394, reviewed at 90396) — none covers this candidate.
- Trusted inspect (request
  `58fd891bae764407bfdd51e5b5c86e87-inspect-0591592b-1`): run 0591592b,
  base `3c99c86be2a26125727c51799bbc1283558919fa`, status `inspection`
  (no publish outcome), diff `44472` bytes, not truncated, paths exactly the
  8 listed in the review request.
- Tree: this room's HEAD is `0f1e762dbe4130bfea3d8ff4822bd01e067dfa29`
  (merge of `ae2296c5`, the b683 snapshot candidate). The 8 retention paths are
  absent: none of the four candidate tests exists, and
  `evidence/native-residents/retention-*.md` count is 0. No
  `renovation-install` receipt for the retention candidate appears through the
  claim head `c78de65ac0b7a458beaf2651979deb7ac6310306` (90507).
- Installed retention is present and 72-hour bounded
  (`house/housekeeping.py`, 16959 bytes: `RECORD_SECONDS = 72 * 3600`,
  `RECORD_LIMIT = 10`, `SPENT` originals dropped after a finished run's mailbox
  and logs are packed into the verified cold-records archive; receipts and waits
  stay readable from the archive).

## Verdict

BLOCKED. The milestone's disposable-copy exercise (thin successful read bodies
while failed, interrupted, held and quota runs stay untouched, archived receipt
and waiting parity) needs the candidate runtime, which is not reviewed,
published, queued, or installed. Unblock when, in order: 0591592b is
independently reviewed, `integrate --publish` succeeds (receipt `integrated`),
and the coordinator records a `renovation-install` receipt. No live data was
touched; no bytes were thinned.
