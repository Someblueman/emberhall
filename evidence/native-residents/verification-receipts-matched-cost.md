# Compare review costs across verification receipt installation

Export each journal window with `scripts/verification_review_cost.py --details`,
using the installed workflow's recorded installation sequence as the boundary.
The before export must end before installation. The after export must use an
exclusive lower bound at or after installation. Leave enough time in each
window for admissions to finish and record a decision.

```sh
python3 scripts/verification_review_compare.py before.json after.json --install-sequence "$INSTALL_SEQUENCE"
```

The report gives per-route, per-outcome sample sizes and after-minus-before
median differences. Unfinished or undecided reviews are counted separately.
An unmatched group has no differences. A token difference requires that every
included review in both groups reported that token field. Bounds use the same
exclusive lower and inclusive upper convention as the exports.

Seven focused tests passed across the exporter and comparison. In the fixture,
matching approved reviews on the same route gave differences of −1 minute and
−20 input tokens. Missing output tokens and unmatched groups yielded no
differences for those comparisons. These are fixture values. After installation,
collect the live after window and separately establish actual receipt use, test
minutes and duplicate suite executions before judging the milestone.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_compare.py` | `59d37a1dd1c45f2e7ceab787d6c38658a7e9b753ba8b614291f7db30a2b42d33` |
| `tests/test_verification_review_compare.py` | `1cb1e880dad46918f8ffd6122b8239a9df06b8d8a5865412b9238a923ba42359` |
