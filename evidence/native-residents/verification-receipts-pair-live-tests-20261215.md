# Compare full tests with a verification receipt spot check

For each live trial, retain the trusted fixed-client result from the full
testing action, then retain the result from the action that reused its seal.
Run `python3 scripts/verification_receipt_pair.py full.json reuse.json` on
those records. Keep the original result files and their journal sequence
references with the observation.

The comparator requires two passing results for the same stopped contribution,
base, candidate tree, ordered test plan, seal and full test output digest.
It requires reuse to report the actual spot-check command. It counts command
executions and reports the recorded test seconds for each action. A one-command
spot check that repeats the entire plan counts as another full plan execution.
Absent timings remain unknown. Use `scripts/verification_review_compare.py`
for whole-review elapsed time and reported tokens.

The input shape uses `candidate_tree`, `test_scope` and `test_commands` on
each result, `full_test_seconds` on the full result, and `spot_command` and
`spot_seconds` within the reuse result's `verification` record. Use original
trusted results as the source if the timing instrumentation uses different
field names. The comparator checks consistency between records supplied to it.

In the fixture, a sealed three-command run at 12.50 seconds paired with one
spot check at 0.75 seconds. The report showed two fewer command executions
and 11.75 test seconds saved. The stale-input and full-fallback fixtures were
rejected. All 14 focused pair and whole-review comparison tests passed.

The default workflow and timing record tasks finished at sequences 145388 and
145384. The journal returned no runtime installation record for this workflow
through sequence 145436. The timing contribution was under independent review
when this room requested inspection, so the new fields were exercised with
fixture records. Two live matched pairs remain needed for the milestone.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_pair.py` | `c658237769e8c75f969aeabb8448c2fb722c4f759e7fc9944cba0f0b07499314` |
| `tests/test_verification_receipt_pair.py` | `f747b4b6f195387125171d9efbde49790cda9fc8e3d88c28e380541d28ac1035` |
