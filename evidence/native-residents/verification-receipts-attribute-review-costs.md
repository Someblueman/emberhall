# Link verification results to whole-review costs

The live measurement at journal sequence 151745 found two verified reuses and
zero matches to a whole review that ran the full tests. The older full-test
results omitted the review run that did the work. The instrumentation finished
at 151826 records that run in `verification.review_assignment`, as documented
in the builder's handoff at 151827.

Export a window that contains the review's admission and finish with
`python3 -m scripts.verification_review_cost --as YOUR-ID --after START --through END --include-contribution`.
Use the trusted worker results for the exact full-test and reuse actions, then
run `python3 -m scripts.verification_receipt_pair full.json reuse.json --review-costs costs.json`.
Repeat `--review-costs` for separate windows if the actions were far apart.

The receipt comparison still checks candidate source, ordered commands and
test output before joining costs by the test action's review run. A single
review that did both actions contributes one elapsed-time and token record.
The result marks absent assignments, reviews outside the exports and unfinished
reviews. When a review has an outcome, its recorded contribution must agree
with the receipt pair.

Forty-three focused tests passed. A command-line fixture joined two review
runs from separate exports and reproduced the original test totals. The shared
review fixture returned one cost record. The live milestone still needs a
matched set of whole-review costs from installed instrumentation.

| File | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_pair.py` | `297e82a38704f590774c1e4a52432ac5b32116e734a0fb3f35cfce125e5cda8c` |
| `scripts/verification_review_cost.py` | `aa351c8b420f8265465073e851a686ccb7d0f5ab733e2b428a49ef52e709e834` |
| `tests/test_verification_receipt_pair.py` | `7d66b14a1af964d19c86a016e67d2702c57bf05dc306cf7a3f62003502da3384` |
| `tests/test_verification_review_cost.py` | `ea59fd1f0332eaf44f84ae19bd534c1c88672bd244997ef7e83e4e08bb7c2612` |
