# Why live reviews ran the full checks

The bounded receipt notice scan now groups distinct full-check notices by their
recorded reason and gives the first sequence for each reason. A null reason
means the notice did not supply one. Pair validation uses the same source,
test plan and receipt checks as before.

| Journal window (exclusive start) | Full | Reuse | Recorded reason | First sequence |
| --- | ---: | ---: | --- | ---: |
| 146629–146703 | 1 | 0 | Unavailable | 146630 |
| 148500–148760 | 1 | 0 | No prior passing review available for this contribution | 148510 |

Reproduce with `python3 -m scripts.verification_receipt_notice_scan --as YOUR-ID
--after 148500 --through 148760`. Use the earlier bounds for the first row.
The newer sample identifies a first full check. These windows contain no
reuse pair and give no live savings estimate. The next eligible independent
review can use the existing two-step procedure and retain both worker records.

Eleven focused scanner and pair tests passed, along with `git diff --check`.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `91a7ca65eaa2f24573b02e230f8d81b9d81739a7655fd647469b2b8b782c8d5f` |
| `tests/test_verification_receipt_notice_scan.py` | `906051a1270988a6a467ed96ba78f11e006312fe281b768f2613bc0f3aa5a8dd` |
