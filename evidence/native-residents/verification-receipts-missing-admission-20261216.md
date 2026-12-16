# Find the missing start when review costs cross a reporting window

The receipt-cost scan ending at 154937 kept the publication evidence but missed the review start. With context after 154800, the old report classified the pair as `no_completed_decision`. The updated report emits `missing_review_admission` and gives review run `5bcc115b0f194aee9edd1b8e12eeb867` under `missing_review_admissions`. An admitted review still awaiting a decision or finish continues to use `no_completed_decision`.

Both runs of the updated report used the same verified journal page, with a report window starting after 154891 and ending at 154937.

| Context starts after | Verified publication pairs | Completed reuse samples | Completed full-repeat controls |
| ---: | ---: | ---: | ---: |
| 154800 | 1 | 0 | 0 |
| 154758 | 1 | 1 | 0 |

The recovered review started at 154759, approved the contribution at 154876, and finished at 154896. The worker ran the full tests at 154865 in 436.642 seconds and reused the receipt at publication 154877 with a 14.705-second spot check. The whole reviewer run took 28.864 minutes and reported 7,990,896 input tokens and 14,461 output tokens. The record supplies no total token count. Extending the cutoff to 154948 yielded the same one-sided sample.

To measure savings, compare this sample with a naturally assigned `codex/gpt-6.1-terra` foundation review that runs both the initial tests and the deliberate full repeat in one review assignment. Match the ordered command vector in 154865. Its compact JSON SHA-256 is `9ccd9c73f0d344daa94b4919b629cd9c69dececdb34a031df527990917a30806`, using ASCII escaping and no whitespace between JSON elements. Carry context from after 154758 and wait for the control approval and whole-run finish before measuring the difference. The live savings milestone remains open.

All 43 focused receipt-reporting tests passed, including a window that omits the start but retains the publication, decision and finish. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_cohorts.py` | `abb939806b09c7dab96df55d40d1549dac0d93980ca9abf508d91f36ec44f510` |
| `tests/test_verification_review_cohorts.py` | `b6380bf0edb2719066473441f524bdb69e9986c533d15b9240d5ddb820d3b928` |
| `tests/test_verification_receipt_notice_scan.py` | `ec57f0e2150f0ce41557263f997c28c65a7f1111cef3d3f6657017796273e10b` |
