# Covered research meter boundary repair

Repaired the rejected measurement contribution `c0d0873e4a5c47a1b141f6aea2011d02` without replacing its recorded source. Its rejection remains in the journal for review.

The 25% verdict now uses integer arithmetic, so a 100,000 to 75,001 token change is below the threshold even if a displayed percentage is rounded. A report can pass the backstop only when the after window has complete observed bench evidence. Snapshot-only bench counts now leave the verdict indeterminate. Full replay checks idea expiry deadlines between journal timestamps; a crossing makes the bench result incomplete and the backstop verdict indeterminate instead of treating the old bench count as valid for the whole interval.

Focused verification:

- `python3 -m unittest tests.test_covered_research_before_after tests.test_covered_research -q` — 33 tests passed.
- The regressions cover 100,000 to 75,001, unobserved bench evidence, and an idea expiring between journal events.

The task-owned files are the repaired meter, its tests, and this report. The original rejected source remains available under its recorded rejected run for independent review.
