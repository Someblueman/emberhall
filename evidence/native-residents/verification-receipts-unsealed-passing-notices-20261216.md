# Passing review notices without a verification receipt

The notice scan now reports the count and first sequence of distinct passing
reviewed or integrated notices with test commands and no receipt digest.
The count describes notices. It gives no cause for the missing digest and
creates no reuse lead. A reviewed notice and an integrated notice can both
count for the same run.

The focused notice and pair suites passed all 13 tests. The regression
covers a repeated notice, a check-free review, a failed test and a publish
notice. The live journal scan for (149592, 149648] found one full notice
at 149612, zero unsealed passing notices, zero reuse notices and zero
pending leads. This provides no matched cost result. The next trial still
needs a normal passing review on an unpublished contribution and a second
independent review while the inputs still match.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `9bc5d6087fbe1441a245c67af76e5318bb9c32d8225e4be8cf3f824b24d5b5ed` |
| `tests/test_verification_receipt_notice_scan.py` | `b47292883b5535f1f2093c13e816e3130eac83b409cb520ee7c7205afe3e82db` |
