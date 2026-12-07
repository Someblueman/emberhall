# Narrow Ledger seeded live report on the retained history

Owned files: `scripts/narrow_ledger_report.py` (unchanged),
`tests/test_narrow_ledger_report.py`, this note. Disposable copies only:
the live journal is never touched.

Run from the source root:

```sh
python3 scripts/narrow_ledger_report.py \
  --seed-bundle evidence/house-checkpoint-6992-afternoon20261115.bundle \
  --expected-anchor 74339de5dda84c799fe43650ba273a84de31ba8a
python3 -m unittest tests.test_narrow_ledger_report -v
```

## Result (seeded, 2026-12-07, wall 30.8 s)

Seed bundle SHA-256
`fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b`.
Foundation `74339de5dda84c799fe43650ba273a84de31ba8a`. Three trial
rounds of twelve 12,000-byte messages appended after the seed, on top
of the original cut. Every comparison below is against an independent
stock restore of the same cut.

| Cut | Hot before seal (bytes) | Hot after seal (bytes) | Cold after seal (bytes) | Events |
| --- | --- | --- | --- | --- |
| Original (seed) | 9,833,507 | 347 | 11,404,817 | 6,992 |
| Round 1 | 152,102 peak | 347 | 11,558,087 | 7,004 |
| Round 2 | 151,729 peak | 347 | 11,710,917 | 7,016 |
| Round 3 | 151,695 peak | 347 | 11,863,700 | 7,029 |

Four brief numbers:

| Metric | Value |
| --- | --- |
| Live bytes after seal (hot) | 347 B (0.0003 MB) |
| Hot budget | 163,840 B — within budget on every round (peak 152,102 B) |
| Cold bytes final | 11,863,700 B |
| Sealed replay | 1.61 s (second full recover) |
| Parity | 7,029/7,029 ordered canonical events, head `b87b701d…` matches stock restore |

Cold-only recovery matched every ordered canonical event and the full
reduced state at the original cut (6,992 events) and the final cut
(7,029 events). The first archived write retried as a replay at
sequence 6,994 with no journal change. Final stock control occupied
11,945,043 B. The cold archive is larger than the stock control
because it holds the seed plus the trial appends; the point is that
hot returns to 347 B after each seal while recovery stays complete.

What was not run: no checkpoint-bound claim about the full-state
checkpoint at real scale (that is the separate repair task owning
`scripts/narrow_ledger_growth.py`); no live-journal use; no writable
restoration followed by a repeated seal.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_report.py` | `cf2f71e881e4172806161291e6bbe782bb1fe899bc0c076a50d8be3b5ebac5df` |
| `tests/test_narrow_ledger_report.py` | `f4a9bd96fb67656cf515ab4882dabcd4134283de399bc8f328c212a9b72fdb96` |

Evidence: temporary `hot.git` plus `cold/pack/*.pack|*.idx`; recovery
replays from the foundation with checkpoints disabled and compares
events and state against the stock restore.
