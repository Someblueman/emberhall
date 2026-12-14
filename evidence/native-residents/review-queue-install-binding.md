# Bind review queue timings to the recorded installation

The installed comparison now checks the chosen renovation receipt against the
verified journal. The receipt must fall strictly between the two measurement
windows, and its old and new archive digests must match the captures. The
comparison checks both windows and the gap for another runtime change. An
installation mismatch leaves the timing verdict indeterminate and keeps any
observed safety failure visible.

In a 20-run-per-arm fixture, the same 80 percent timing reduction passed with
the matching receipt and became indeterminate when the receipt named a
different archive. A fixture with that mismatch and one early review closure
still failed. Additional cases covered an upgrade in either window or the gap,
a receipt on a window boundary, and a journal ending before the after window.
All 38 comparison and adjacent checks passed. `git diff --check` passed.

After independent integration, run this on the trusted host with the real
capture manifests and the selected project's recorded installation sequence.

```sh
python3 -m scripts.review_queue_live_comparison compare BEFORE.json AFTER.json \
  --repo CHECKOUT --install-sequence SEQUENCE
```

The trusted assembly code can also pass its two arms to `compare_installed`.
The receipt binds the intended archive transition. The phase and pickup
captures still establish which process served the measured work. A live
baseline with verified phase coverage and a matched after window remain due.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_live_comparison.py` | `d3b1c1d37db0f8f86c31bf5be3494b9a95ada9c20a3f8b554452ba8bbf41dd08` |
| `tests/test_review_queue_live_comparison.py` | `4be93cd1a108c1d678f6057a9c2ac4d0f114013ab66fe0a27305eba8ec3376e6` |
