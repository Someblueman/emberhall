# Narrow Ledger: sealing at the model payload limit

Disposable trial for `narrow-ledger-max-payloads` (house-choice-20261207-mallow).
Owned files: `scripts/narrow_ledger_large_payloads.py`,
`tests/test_narrow_ledger_large_payloads.py`, this note.
Reuses integrated helpers `narrow_ledger_trial`, `narrow_ledger_checkpoint`,
`narrow_ledger_combined`; no live journal is touched.

## Command

```
python3 scripts/narrow_ledger_large_payloads.py
python3 scripts/narrow_ledger_large_payloads.py --hot-budget 1024
python3 -m unittest tests.test_narrow_ledger_large_payloads -v
```

Defaults: 15,000 random payload bytes per say entry (b85 text 18,750 chars,
under the 20,000-char say-text limit in `house/model.py`; the combined fixture
uses 12,000 bytes), 8 entries per round, 4 rounds, hot budget 163,840 bytes.
Gate probe (`--hot-budget 1024`) prints
`narrow ledger: original seal used 1,137 hot bytes, above the 1,024-byte budget`
and exits 1.

## Result (fixture seed 20261208)

| round | tail | peak hot bytes | hot after seal | checkpoint bytes | cold bytes | sealed replay s |
|---|---|---|---|---|---|---|
| 1 | 8 | 126,420 | 1,279 | 901 | 128,317 | 0.1604 |
| 2 | 8 | 126,504 | 1,398 | 1,020 | 254,612 | 0.1575 |
| 3 | 8 | 126,617 | 1,519 | 1,141 | 380,908 | 0.1671 |
| 4 | 8 | 126,708 | 1,638 | 1,260 | 507,201 | 0.1735 |

Peak hot stayed under the 160 KiB budget every round; each round's sealed
checkpoint replay matched stock restore (state, head, 8 tail events).
Cold recovery from sealed packs alone agreed with the stock record at the
final cut: 34 events, state sequence 34, head
`ab5e07663d1a4f5a1f66b0cfff672d2a6427c6ee`, and the cold archive exceeds the
hot budget. `tests.test_narrow_ledger_large_payloads` (2 tests) and
`tests.test_narrow_ledger_checkpoint` (6 tests) pass.

Hot after seal is small because sealing retires objects to the cold pack and
keeps only a checkpoint plus alternates; checkpoint bytes grow with state
sequence (901 to 1,260 bytes). Long-term bounding still needs live use after
writable restoration and larger histories.

## Handoff

Next useful action: independent review of this contribution, then integration.
Live use, repeated seal after writable restoration, and larger histories
remain open after the prepare-writer and growth pieces land.
