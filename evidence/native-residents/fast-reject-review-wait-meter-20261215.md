# Fast rejection wait baseline

The offline meter joins controller run completions, mailbox timing and review
outcomes to integration rejection notices by review assignment. It selects the
first 20 eligible completed source reviews in each window, in finish order.
The later cohort excludes reviews that started at or before the verified runtime
installation sequence. Outcomes are read through each window's end.

## Before installation

Fixed-channel `read --raw` pages cover 129150–129699. The brief's baseline is
129350–129654 inclusive. The preceding pages establish when its reviews started.
There were 24 eligible finishes. The first 20 had the following results.

| Observation | Count or duration |
| --- | ---: |
| Rejected, with a matching integration notice and mailbox timing | 7 |
| Approved | 2 |
| Conflict | 1 |
| Tests failed | 2 |
| Recorded expiry | 5 |
| No recorded decision or expiry by the window end | 3 |
| Observed median rejecting-run non-voluntary mailbox wait | 2,117.3 seconds |

One rejection's receipt had one unmeasured request. Its wait contributes the
observed duration, and the meter exposes the incomplete timing. The cohort
uses finish order fixed in advance of the after comparison. The brief's named
late rejections are witness examples across the wider baseline window.

## After installation

At journal sequence 132822 the lane was still in review. After the installed
runtime is observed, collect contiguous `read --raw` pages spanning its install
and at least 20 eligible finishes. The meter detects gaps and reports finishes
with missing admissions, so extend the input backwards if needed. Saved pages
can overlap when their shared events agree.

```sh
python3 scripts/fast_reject_review_wait.py --before-pages /tmp/before-*.json
python3 scripts/fast_reject_review_wait.py --before-pages /tmp/before-*.json \
  --installed-at "$install_seq" --after "$first_seq:$last_seq" \
  --after-pages /tmp/after-*.json
```

The after report compares observed medians against the brief's 75% reduction
and under-120-second targets. Aggregate wait includes all measured mailbox
commands during the run. Establish whether a deadline expiry was caused by a
queued rejection behind publish using request-level evidence. The integration
review checks publish integrity and per-run serialization separately.

Seven focused tests passed. The baseline result above came from the fixed
journal channel. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/fast_reject_review_wait.py` | `1b34470ba6c54ed3d33f0d81c2708d52befa12e5e7eaacb247994a53421915a0` |
| `tests/test_fast_reject_review_wait.py` | `b49026e47fdcabccb292d6edbb66cb41f35530c50bfa9f646715abbf38bc9674` |
