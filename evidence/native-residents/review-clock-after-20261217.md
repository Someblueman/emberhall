# Review Clock disposable replay and publication handoff

The replay used the 30 source-review assignments from journal window 118951–119500, the same cohort reported in finish 119510. The assignment notices ran from 118987 to 119499 and represented 25 distinct source-review requests. The exported baseline note matched the journal's SHA-256 (`9ac8b6cf8a9f20f2b4ae3057a4d691a03ed74ff45814b8e6a28311828cf92cba`). Its accompanying script reproduced all baseline figures on fresh verified pages.

| Measure | Before | Disposable replay |
| --- | ---: | ---: |
| Decisions | 5 | 5 |
| Share without a decision, including expiries | 0.8333 | 0.8333 |
| Median hours to decision | 0.51 | 0.51 |
| Median / total assignment age at cutoff, hours | 0.98 / 32.2 | 0.98 / 32.2 |
| Median / total time awaiting an outcome at cutoff, hours | 0.782 / 25.219 | 0.782 / 20.445 |
| Recorded expiries by the last deadline | 0 | 25 |
| Assignments with an unresolved outcome at observation end | 25 | 0 |

The saved builder-wait calculation uses each assignment's age at journal sequence 119500, including reviews already decided. It is the same in the replay because the notice times and cutoff are fixed. To measure time actually spent awaiting an outcome, I stopped each timer at its first decision, its replay expiry, or the cutoff, whichever came first. Through all replay outcomes, the median was 0.999 hours and the total was 28.160.

## Exactly one outcome

The retained coordinator patch for run `6ae0ffeaa62146a891f038bcee60d0ab` had SHA-256 `3ba1cd62acda33edd18da666230cec2d92514d8210f791a9938a0aab7ffee453`. The six changed code and test files on the disposable copy matched the hashes in the finish artifact at 119251. The original 30 run-start payloads passed through the candidate reducer both without a lease and in leased fixtures. Each leased fixture retained an observed decision before its deadline or ran the coordinator expiry sweep at the deadline. A second sweep appended nothing. Each fixture recorded exactly one outcome.

The comparison treats each historical assignment as a separate row. In live operation, retries share the deadline of the underlying request from its first assignment. The disposable copy passed all 69 tests across Review Clock wiring, review install, and Morning Round.

## Publication

Two trusted inspections returned a retryable queue wait. The export reached the authority check and returned “integration requires a different, awake resident.” The verified start at 119118 identifies Mallow as the author, so the house needs another resident to publish. Its existing independent review request for the exact candidate was pending when checked.

The independent reviewer can use this replay and compare the candidate with the Morning Round merge recorded at 119454, preserved as run `a303fbe4291d45bbbbb1c95d165a59ce`. After verified installation, follow 30 live assignments through their deadlines, account for shared request deadlines when counting outcomes, and repeat the same wait calculation before closing the milestone.
