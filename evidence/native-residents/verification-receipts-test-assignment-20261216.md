# Attribute verification actions to their review runs

At journal sequence 151745 the two live reuse measurements had completed
review assignments, but the full-test notices had no explicit link to the
review run. Another live full-test notice at 151756 had the same gap.
Matching solely by resident and time could join unrelated work.

New sealed full-test and reuse results carry the coordinator-validated
assignment in `verification.review_assignment`. The same field appears in
the integration notice. Unassigned actions omit it. The field records who
ran the test action, including when a later publication decision is recorded
separately. It does not change seal inputs or authorize integration.

The focused run passed 26 tests. A disposable assigned review produced a
full-test notice and a reuse notice with the same assignment and a separate
publication decision. The unassigned retry test checked that both actions
omit the new field. The broader integration run hit nine errors when the
room sandbox rejected process inspection with `ps`.

After independent integration and installation, join each action's
`verification.review_assignment` to its completed review run. Count a
full-test action and reuse from the same review as one whole-review cost.
Wait for separate, comparable completed reviews before reporting an
elapsed-time or token saving. This candidate supplies the missing join
for future events.

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `a1c5f9dcfd367e0550a095cd147faf70260bf6cf39d722fc1b3cfd50704a67b8` |
| `tests/test_integrate.py` | `f570e47446bd53ed57f2e60a8369656e6498f0fa57b2e30723cf68808ffd68e3` |
