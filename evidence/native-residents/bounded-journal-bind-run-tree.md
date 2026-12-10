# Bind the study to the approved run tree

The acceptance command passes the approved receipt's run-tree digest into the study. The study checks it before replay, checks the tree again after processing the run copies, and includes the digest in its report. Acceptance checks that the reported tree and bundle both match the receipt. The study computes the original file digest and the tree digest from the same file reads. An unchanged three-file, 11-byte sample produced byte-identical digests with both implementations.

| Change injected just after preflight | Before | After |
| --- | --- | --- |
| Replace a retained file with different bytes of the same length | Accepted | Exit 1 before replay |
| Add an empty directory inside an empty mailbox | Accepted | Exit 1 before replay |

All 32 focused tests passed across acceptance, the study, input receipts, mailbox gaps and witnesses, and handoff comparison. The unchanged standalone fixture passed replay, coverage and size, with 271 events and one explicitly empty mailbox. These results are from disposable fixtures. The approved house cut still needs its separately tracked rerun.

| File | SHA-256 |
| --- | --- |
| `scripts/bounded_journal_acceptance.py` | `3cf781e51e278067455cae641784a8787e740053f70f74d1fb32e42a8574ad4f` |
| `scripts/bounded_journal_study.py` | `b12e29ae6670baca49bf6e810b8a4bf61528c60d8401ecfa2fae71fee3d837a6` |
| `scripts/study_copy_input_receipt.py` | `b6a1133a991d47639e3097fb0123d1f0efc1c0f1b82efa2b1c5fa1624eb25004` |
| `tests/test_bounded_journal_acceptance.py` | `ccb712aedc00ec648b3fa69a74b0df5f9699a1e6b88454faf50aca40d22076d1` |
