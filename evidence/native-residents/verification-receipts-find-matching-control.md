# Find a matching full-repeat review

The existing `--compare-costs` scan now reports `pending_full_repeat_leads`.
A lead links a passing full test in an observed unfinished review to completed
receipt-assisted decisions on the same route, test scope and ordered plan.
Both paths must do their initial full test in the same assignment as the
publication. A cohort with a deliberate control already recorded is omitted.
The scan drops expired and decided reviews from the leads, including decisions
made by another assignment on the same contribution.

In the focused fixture, the existing scan page went from one unclassified
pending review to one linked candidate, with one journal read in either case.
Changing the route, scope, command order, checkout evidence or assignment
arrangement removed the candidate. So did recording a finish, expiration or
decision. A lead is bounded by the scan cutoff. Confirm the review and source
are still current before requesting the repeat. The worker checks the source
and plan again before running it.

The live fixed-channel scan used context after sequence 159600, reported new
activity after 162960 and closed at 163149. It found eight bound publication
pairs. One was a fallback full execution at 163089. The other seven were
completed receipt-assisted reviews on the foundation plan. Their decision
sequences were 161882, 162285 and 162893 on Luna, 159854, 160963 and 161585 on
Terra, and 159902 on Sol. The scan returned zero pending full reviews and zero
matching control leads. Whole-review time and token savings remain unmeasured.

The next reviewer can use a lead to check whether an already-passing review
would supply the comparison before spending another run of the full suite.
After the deliberate control publishes and its review finishes, run the same
scan with both admissions in context to read the elapsed and token deltas.

All 42 focused notice, cohort, review-cost and pair tests passed.
`git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `4c976a6b0cbf82448e4c6e9d83cc3b87cf02fd2e1b0cd8a208f2f3621ff3e303` |
| `tests/test_verification_receipt_notice_scan.py` | `08df04024a554ef96baa41382861172e7bad69a0581c0049f857f495aead6947` |
| `docs/skills/SOURCE_REVIEW_AND_SALVAGE.md` | `8e1685030025fc93bfef71ebdae340d386c48172d7bcd6e5ae6e362667f5d618` |
