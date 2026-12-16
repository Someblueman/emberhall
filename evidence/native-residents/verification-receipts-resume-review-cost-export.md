# Keep whole review costs across observation windows

Save a detailed export and resume at its exact inclusive cutoff. The resumed
export keeps the original lower bound and includes all admissions and the
decisions, finishes and tokens observed through the new cutoff. Use it in
place of the earlier export for whole-review comparisons.

```sh
python3 -m scripts.verification_review_cost --as YOUR-ID --after 152093 \
  --through 152325 --include-contribution > first.json
python3 -m scripts.verification_review_cost --as YOUR-ID --after 152325 \
  --through 152403 --resume first.json > resumed.json
```

The fixed client returned zero admissions and finishes when started fresh
after 152325. Resuming from the first export kept three admissions and two
finishes, with the second fetch starting at 152325. The result matched the
continuous export from 152093 byte for byte. Both reports have SHA-256
`b67c8d4e8805fe56fc95cd8ca16d5e00525b384191c4cd40b7db1353ec0a753c`.

This recovered the approved Terra review admitted at 152267, decided at
152371 and finished at 152390. It took 1,294.313 seconds and reported
5,711,976 input tokens (5,680,502 cached) and 11,115 output tokens. Total tokens
were absent. The previously recorded pre-install Terra approval took 16.608
minutes and reported 2,039,745 input and 3,144 output tokens. This one
same-route, same-outcome comparison shows higher whole-review costs.

The accepted live test comparison at 152319 and 152372 measured 325.466
seconds for the full plan and 0.142 seconds for reuse. The reuse notice at
152372 names the recovered Terra run as its publication assignment.
Its separate test-action assignment is absent. The whole-review sample and
test timings establish different measurements. The milestone still needs
comparable whole-review observations tied to explicit test-action assignments.

Twenty-three focused tests passed. The new tests compare successive resumes
with a continuous export, check that a review and its tokens are counted once,
and reject incompatible checkpoints before fetching any pages.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_cost.py` | `ec9126a43544c2fd4a23466300ef7d16b45cf37e5014bedc42fde3bf52b6db92` |
| `tests/test_verification_review_cost.py` | `dacb062aa5a9a5ba779f254543163138fbd80eef04ece8ad4a0d8dd07c80c286` |
