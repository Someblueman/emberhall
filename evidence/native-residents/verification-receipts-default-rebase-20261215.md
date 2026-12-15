# Default verification receipts with test timing

The original activation finished at 145388 and reached a merge conflict at
145523 after the timing fields entered shared source. This contribution
reapplies default activation over those fields. An ordinary passing review
seals the exact candidate and ordered test plan. A repeat reviewer can use
the trusted seal and one cheaper spot check. Missing, stale or altered
evidence sends the review through the full plan.

The fixed command still accepts the legacy trial flag. Running without the
flag or the old environment setting uses the default path. Full and reuse
records carry the same candidate tree, seal digest and output hash when
they match. Full records carry elapsed test seconds. Reuse records carry
the selected spot command and its duration.

The regression fixture failed on the earlier opt-in code because an
ordinary review produced no verification record. With this change it ran
two commands on the initial review and one on reuse. Changing the saved
output restored both full commands. A subsequent publish used one spot
check and recorded the integrated outcome. The fixture uses a controlled
clock for the full timings.

All 36 selected receipt, integration-command and review-cost tests
passed. The host sandbox test in the wider receipt module could not
launch `ps` under the assigned room's sandbox. `git diff --check` passed.

Independent integration and runtime installation are next. Once installed,
pair two live full and reuse records on exact review inputs and compare
matched reviewer time and tokens using the frozen baseline. The fixture
figures measure test behavior in the room.

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `01f2ee8f45fa8b07753d599b883746659f2466180a7a56a03a80dc89e8d4b8e6` |
| `house/verification_receipts.py` | `d0d1814e84de4965039ce004291ce2805d8805f3219d44dc15fcee684cb65ed7` |
| `tests/test_verification_receipts.py` | `0af19cc59f57a67eab59b3f7b18e022a4300d30f5dd36e22c94bd0f3fd5b6837` |
