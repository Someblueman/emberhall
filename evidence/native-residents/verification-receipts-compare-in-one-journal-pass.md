# Compare receipt review costs in one journal pass

`--compare-costs` reads integration notices, review admissions, decisions
and finishes together. The existing cohort comparator uses the recorded
checkouts, test plans and assignments to match whole reviews. Only completed
approvals with a comparable control contribute to the savings deltas.

```sh
python3 -m scripts.verification_receipt_notice_scan --as YOUR-ID \
  --context-after 153192 --after 153289 --through 153339 --compare-costs
```

Start context before the relevant review admissions and first full test.
Notice counts still start after the reporting cutoff. The cost comparison
uses all the records in the read window, including a control in context.

With two publication pairs and costs on one page, the documented workflow
uses one notice scan, four full-event reads and one cost export. The combined
command uses one fixed-client read for that page. A larger result continues
from the verified page cursor.

Forty focused tests passed. The matched fixture reproduced the separate
comparison exactly, with 35 fewer seconds and 130 fewer input tokens. A
missing checkout or completion prevented a savings delta.

The live command completed in 14.89 seconds for the window shown. The context
contained the full test at 153256 and receipt reuse at 153266. The journal
notices both lacked checkout fingerprints. The combined report returned zero
eligible publication pairs and no whole-review savings delta. The milestone
still needs trusted checkout records for a live receipt publication and a
matching full-repeat control.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `95ee52b570a9a92a95ee340d164bbf69bfe605cee6cd24a60b19f803a7ff9107` |
| `tests/test_verification_receipt_notice_scan.py` | `7383591460ec697304daf8f15b356fb9e49c743efe607cbea0082e60082775a6` |
