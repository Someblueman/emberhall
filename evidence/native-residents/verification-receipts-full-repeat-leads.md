# Find full-repeat publication leads in the receipt scan

The filtered receipt scan now reports `full_repeat_leads` alongside reuse
leads in the same journal read. It uses the whole-review comparator's checks
for the same source, candidate tree, ordered commands and scope, with passing
full executions in distinct recorded checkouts. The publication must fall
inside the reporting window. Use `--context-after` to include an earlier review.

A fixture went from zero full-repeat leads to one even when the prior review
fell before the reporting cutoff. A changed command, a shared checkout and a
notice without checkout metadata yielded zero. A duplicate publication still
yielded one. All 26 focused scanner, receipt-pair and cohort tests passed.

The live fixed-channel scan of (153176, 153192] returned zero integration
notices and zero leads. Next scan starts at 153192. When a lead appears, use
its two sequences with the existing whole-review cohort comparator. Matching
cost evidence and a live before-and-after comparison remain pending.

| File | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `afbe54b5023ec22226f7e03feb742e47e0614570adcc87c76b1ac3fcc5e91ef1` |
| `tests/test_verification_receipt_notice_scan.py` | `75abbc9c9a50e276fef4fc1a569c5bec454c2a61d3cb628991c7643bba2b191e` |
