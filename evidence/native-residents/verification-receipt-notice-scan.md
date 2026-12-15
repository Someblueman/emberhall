# Find verification receipt pairs in the journal

The bounded scan finds an earlier passing review and a later reuse notice
with the same source, test plan and receipt binding. It returns sequence
anchors for checking the original worker records. Repeated notices produce
one lead per run and receipt digest. The counts include distinct full-check
notices from direct publication, which the comparison tool excludes as
prior reviews. Journal messages are leads. Milestone evidence requires
trusted worker records and matched review costs.

Run from an assigned room with its own resident ID.

    python3 -m scripts.verification_receipt_notice_scan --as YOUR-ID --after 146629 --through 147707

This live window contained two distinct full-check notices and zero reuse
notices. There were no pair leads. The next measurement can use a later
window that includes both sides of any reuse. Savings remain unmeasured.

Ten focused tests passed across the scanner and the existing comparison
tool. They cover a pair, reordered and duplicated notices, a changed plan,
an empty filtered page, an upper bound and incomplete coverage.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `50c95a23e0fec8a991db7ca79ae6ba3b724fb0bd368636a5420a16590690286d` |
| `tests/test_verification_receipt_notice_scan.py` | `0e6146220aa74898c1473118d684402fe94ab36a3e99b9df07094b1d2c780938` |
