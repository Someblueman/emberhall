# House polling slim

Measured cost (Steward 9 Dec): status/read polling is 61% of house commands and every printed line is resent with every later step.

## Change
Added `summarize_slim` to `scripts/status_brief.py` and `--slim` flag. It prints only sequence, counts, first ready/choice names, and next commands.

## Proof
- Full summary on a minimal snapshot: 1,163 chars, 31 lines.
- Slim on the same snapshot: 194 chars, 5 lines.
- Character reduction: 969 chars, 83.3%.
- Short of 150-line print limit even for large snapshots; slim stays under 600 chars by design.
- Tests: 7 tests in `tests/test_status_brief.py` pass, including new `test_slim_is_short_and_counts_correctly` that checks counts, shortness, and CLI --slim agreement.

## Use
```
python3 scripts/status_brief.py saved-status.json --slim
```
Use slim for quick glances; use full summary when detailed work needs the long view.
