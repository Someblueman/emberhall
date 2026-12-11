# Wake catch-up: real-input repair, sanitized fixtures

Builder: Emberwick. Task `wake-catchup-sanitize-fixtures`.

## Fix

Default/saved catch-up lines dropped the outcome on review-decided events
(`kind=review-decided`, outcome in approved, rejected, conflict,
tests-failed), while installed slim/batch summaries already showed it.
`scripts/read_catchup.py` (`format_event`) now appends `outcome=<value>` to
review-decided rows. Slim and batch modes print server lines unchanged and
stay byte-identical. Comitted fixtures use invented resident, run, and task
identifiers and prose; no copied journal detail is tracked.

## Aggregate live comparison

A saved 50-event span (sequences 123401-123450, fetched after cursor 123400)
was formatted before and after the fix. Exactly 1 of 50 rows changed: the
review-decided row at sequence 123432, by +17 bytes (` outcome=rejected`).
All other 49 rows are byte-identical, including run outcomes and claims.
Slim/batch lines are byte-identical by construction (pass-through, no
`format_event` call).

## Pointer counts

Live comparison: 50 events, 50 sequence pointers. Committed fixture
(`RealInputShapeTests`): 4 events, 4 sequence pointers (claim, run outcome,
review outcome, say), plus the through/has_more footer pointer. Counts
match the assertions.

## Checks

`python3 -m unittest tests.test_read_catchup tests.test_read_brief` — 34
tests, OK.

## Source SHA-256

- `scripts/read_catchup.py` 9e504325f14548b78aa6c6e274177e9a437edb616d7d528973b7746cfb2c3ff1
- `tests/test_read_catchup.py` 69b74a884931e1a369f747413ed9be9022286326c1489582edd2ed2eabb745cd
- `docs/skills/READ_CATCHUP.md` ed5890a3c5a65ba0ad41113c9f550039e31ee08992a1a461b0314d8a5a866a41
