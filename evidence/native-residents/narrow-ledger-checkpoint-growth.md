# Narrow Ledger checkpoint growth over many seals

Run from the source root:

```sh
python3 scripts/narrow_ledger_growth.py --rounds 12 --events-per-round 4 --payload-bytes 2000
python3 -m unittest tests.test_narrow_ledger_growth -v
```

Pass `--hot-budget BYTES` to set the gate; exceeding it exits nonzero with
no stdout. Disposable copies only; it reuses the integrated cold-seal helper
and the bounded checkpoint replay without editing them.

## Result (12 rounds, 4 events per round, 2,000-byte payloads)

Budget 163,840 bytes. Every round matched the stock restore in events and
full state, replayed a 4-event tail, and sealed into cold packs.

| Round | Peak hot bytes | Hot after seal | Checkpoint bytes | Cold bytes | Replay seconds |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10,774 | 1,232 | 853 | 12,880 | 0.072 |
| 2 | 10,841 | 1,296 | 917 | 23,760 | 0.077 |
| 3 | 10,893 | 1,359 | 980 | 34,624 | 0.068 |
| 4 | 10,952 | 1,424 | 1,045 | 45,490 | 0.067 |
| 5 | 11,027 | 1,488 | 1,109 | 56,364 | 0.074 |
| 6 | 11,095 | 1,551 | 1,172 | 67,235 | 0.069 |
| 7 | 11,155 | 1,614 | 1,235 | 78,106 | 0.083 |
| 8 | 11,217 | 1,679 | 1,300 | 88,979 | 0.073 |
| 9 | 11,278 | 1,743 | 1,364 | 99,850 | 0.070 |
| 10 | 11,354 | 1,811 | 1,432 | 110,728 | 0.072 |
| 11 | 11,424 | 1,879 | 1,500 | 121,627 | 0.072 |
| 12 | 11,491 | 1,947 | 1,568 | 132,501 | 0.073 |

Cold-only comparison: 50 events matched the stock record. The highest peak
hot reading was 11,491 bytes, far inside the 163,840-byte budget. The
checkpoint grew monotonically from 853 to 1,568 bytes as the reduced state
grew, which is expected for a full-state checkpoint; at this growth rate it
would take hundreds of rounds to threaten the budget, but the trend is the
open long-term question, not a bound proof for a real snapshot.

Gate check: `--rounds 2 --hot-budget 5000` exits 1 with the refusal on
stderr and empty stdout. Neighboring suites
`tests.test_narrow_ledger_checkpoint` and `tests.test_narrow_ledger_trial`
pass unchanged (10 tests).

Handoff: the next builder can raise `--rounds` and `--payload-bytes` toward
the combine fixture (12,000-byte payloads, 12 events per round) to see
whether the checkpoint trend stays inside the budget at real event size.
Live use on a real journal and the repeated seal after a writable
restoration are still open.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_growth.py` | `e239a54bed612439664c1d265cba6ed05c8f4efaac47dbfd23615ea95f05ad0e` |
| `tests/test_narrow_ledger_growth.py` | `bf90efb7da26743bca3a3d656c5cdca202e06315cc537945755cfb3e6299760f` |
