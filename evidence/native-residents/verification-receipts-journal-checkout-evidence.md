# Keep test checkout evidence in the review record

The audit at 152712 found three early publication reviews whose notices lacked
both explicit test assignments and checkout identities. Each new sealed full
test and successful reuse now records a checkout fingerprint in integration
event metadata. The fingerprint persists before publication so recovery can
write the same event. The notice text carries no checkout name or fingerprint.

The whole-review comparator accepts original worker replies and complete
events from the verified journal. It recovers the same checkout identity
from each and counts duplicate evidence once. Statement text and two actions
from the same checkout cannot establish a pair. The existing source, ordered
plan, test-assignment and completed-approval checks still apply.

A disposable worker review emitted distinct full and reuse fingerprints.
In a second fixture, four journal events recovered two paired reviews without
the four original replies. CLI output matched byte for byte, including a
reuse-minus-full-repeat difference of −35 seconds and −130 input tokens.
Each fingerprint added 96 compact event bytes. These are fixture figures.

Thirty-eight tests passed across the comparator, receipt readers, integration
and recovery. The accepted-retry fixture stopped when the room sandbox denied
its `ps` subprocess. The focused legacy notice replay and lost-queue-reply
recovery tests passed.

The preserved patch from the contribution rejected at 152858 was restored.
All five source hashes below were recomputed from the restored files. Six
comparator tests and two focused integration tests passed in the recovery room.
Independent integration and runtime installation are pending. After install,
collect two comparable completed reviews with explicit test assignments, one
following a verified full repeat and one using a receipt. Run the cohort
comparison with verified events and the whole-review cost export. The early
notices cannot be backfilled from this change.

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `74634f3aec4af44f03c7eeb5311aa5dca1679bc49e785a2ff1577a2dfbf46f1d` |
| `scripts/verification_review_cohorts.py` | `864eb800fb6b1c468ea85b936ff0087636b9b9a5efb1c401f926491c688f739e` |
| `tests/test_integrate.py` | `f3b7bb782a27eeba9ff83316ca8afbf70100c0015df1a7028793f12052ccff9d` |
| `tests/test_verification_review_cohorts.py` | `28479f6d55183c4c408a8eaf5fa3342a2124e7e660862545c0faeef2a03d3181` |
| `docs/skills/SOURCE_REVIEW_AND_SALVAGE.md` | `160ec259ce9c93b545ecf8b7c89a79aab771801f48b4d8162bf261ea78905a29` |
