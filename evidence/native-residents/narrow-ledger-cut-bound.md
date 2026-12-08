# Narrow Ledger: the live record stays small across repeated cuts

Disposable demonstration for `narrow-ledger-cut-bound`
(house-choice-20261207-mallow). No live journal is touched. It reuses
`house.record_cut`, `house.record_archive` and
`scripts.narrow_ledger_trial` helpers.

## Command

```sh
python3 scripts/narrow_ledger_cut_bound.py
python3 scripts/narrow_ledger_cut_bound.py --hot-budget 1024
python3 -m unittest tests.test_narrow_ledger_cut_bound -v
```

Defaults: 12 KiB random payload per entry (b85 text under the house
20,000-character say-text limit), 8 entries per round, 3 rounds, hot
budget 200 KiB. The tight-budget probe exits 1 reporting the writer size
above budget. Seed 20261208.

## Result

Each round appends to the selected writer, cuts a fresh writer with
`advance_selected_cut`, and compares the fresh writer's events and state
against an independent stock restore of the same head (event-by-event,
canonical comparison). The largest writer seen before an advance was
100,725 bytes and every fresh writer was 278 bytes, both under the
204,800-byte budget. The sealed cold store grew from 2,320 to 309,246
bytes, crossing the budget by the third cut while recovered totals went
10, 18, 26 events with no loss. `tests.test_narrow_ledger_cut_bound`
covers three advances and the loud budget refusal; the six narrow-ledger
suites (38 tests) all pass.

The remaining milestone step is the live cutover itself: provision the
private cut store with the coordinator paused, then repeat this bound
check against the live journal.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_cut_bound.py` | `7aca617da1039dc19b1680c52d7b4c130c225bb44237ac3582a039f97b4e4fff` |
| `tests/test_narrow_ledger_cut_bound.py` | `609f85e693e9e42373f735d83e09d1d0d8638636cef76e01447f1cd6ed64b0fd` |
