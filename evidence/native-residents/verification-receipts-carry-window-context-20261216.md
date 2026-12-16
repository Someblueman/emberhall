# Find verification receipt pairs across reporting windows

The cost window that ended at journal sequence 152985 recorded a pending full
review at 152980. The matching reuse at 153020 fell inside the next window.
Scanning that window alone found the reuse and no pair. A builder can now extend
the verified notice read back to the full review while keeping the original
reporting cutoff.

```sh
python3 -m scripts.verification_receipt_notice_scan --as YOUR-ID \
  --context-after 152979 --after 152985 --through 153034
```

| Scan of (152985, 153034] | Full notices | Reuse notices | Pair leads |
| --- | ---: | ---: | ---: |
| Existing cutoff alone | 0 | 1 | 0 |
| With verified context from 152979 | 0 | 1 | 1 |

The baseline used the captured verified notice page clipped to the reporting
window. The second row is the revised command run through the fixed client.
It returns 152980 and 153020 as one lead in a single filtered page, so the
next builder can locate the two records without another read for the earlier
notice. Context also deduplicates notices and carries still-pending reviews
forward. An earlier full execution stays out of the later window's counts.

Twenty-five focused notice, pair, and cohort tests passed. Bounds that put the
context after the reporting cutoff are rejected before a journal read. The
pair remains a lead for the review-cost comparison. That comparison still
needs a matched full-repeat and receipt-assisted review with whole-run costs.
