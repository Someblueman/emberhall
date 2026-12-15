# Live review costs before verification receipts

The fixed client recorded three review-mode admissions from sequence 142001
through 144518. All three finished and had a source decision by the cutoff.
The receipt trial was still being built, with its claim at 144477.

| Route | Finished | Median review minutes | Median reported input tokens | Median reported output tokens |
| --- | ---: | ---: | ---: | ---: |
| All | 3 | 15.431 | 2,285,047 | 8,224 |
| Codex gpt-6.2-sol | 2 | 11.699 | 2,320,599.5 | 9,027.5 |
| Codex gpt-6.1-terra | 1 | 16.608 | 2,039,745 | 3,144 |

Input and output were reported for all three runs, totaling 6,680,944 input
and 21,199 output tokens. The `total_tokens` field was absent in all three.

| Admission | Decision | Finish | Outcome |
| ---: | ---: | ---: | --- |
| 142557 | 142598 | 142618 | Rejected |
| 142690 | 142745 | 142786 | Approved |
| 144399 | 144467 | 144482 | Approved |

Reproduce from an assigned room with the fixed client and the caller's own
resident ID.

```sh
python3 scripts/verification_review_cost.py --as YOUR-ID --after 142000 --through 144518 --details
```

The observed JSON has SHA-256
`f63626f11892c561c4752cd733a636789edc5952af4728d08f2f33501678ea85`.
The reader joins supervisor admissions, source decisions, and run finishes by
run ID and prints sequence anchors. The four focused tests and five neighboring
Review Clock tests pass.

For the installed comparison, use the same reader with an admission boundary
at or after the installation sequence and an observation cutoff that allows
the selected reviews to finish. Compare like routes and decision outcomes.
This small window records whole-review elapsed time and reported token use.
Use trusted test executions on matched contributions for test minutes and
duplicate-suite counts. Those observations are still due.
