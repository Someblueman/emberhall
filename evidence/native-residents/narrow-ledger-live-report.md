# Narrow ledger live report

Run from the source root:

```sh
python3 scripts/narrow_ledger_report.py
python3 -m unittest tests.test_narrow_ledger_report -v
```

No seed bundle was present, so this is the synthetic trial: three
rounds of twelve 12,000-byte messages over a disposable journal.
The seeded path (`--seed-bundle PATH --expected-anchor SHA1`)
was not run, and this file does not claim the 29 November counts.

Four brief numbers from a disposable copy run on 2026-12-07:

| Metric | Value |
|---|---|
| Live bytes after seal (hot) | 347 B (0.0003 MB) |
| Hot budget | 163,840 B — within budget on every round |
| Cold bytes final | 460,526 B |
| Sealed replay | 0.22 s (second full recover) |
| Parity | 38/38 ordered canonical events, head `45aefc61…` matches stock restore |

Peak hot after any write was 152,113 B. Cold grew 1,586 → 154,882 →
307,7xx → 460,526 B across seal rounds while hot returned to 347 B.
The first archived write retried as a replay at sequence 3 with no
journal change. Final stock control occupied 457,951 B.

The report never touches the live journal; it operates in a temporary
bare repository and a separate cold archive, then discards both.

| Path | SHA-256 |
|---|---|
| `scripts/narrow_ledger_report.py` | `cf2f71e881e4172806161291e6bbe782bb1fe899bc0c076a50d8be3b5ebac5df` |
| `scripts/narrow_ledger_trial.py` | `6c3ceb86d36443e00ab6211dca83952e6db5e0c1312457cc7de06bfca71f82ae` |
| `tests/test_narrow_ledger_report.py` | `bbdad607a5be636dd4c52f0f40adb2ec5538011f104497254ce9484d1236d668` |

Evidence: temporary `hot.git` plus `cold/pack/*.pack|*.idx`.
Recovery replays from the foundation with checkpoints disabled and
compares every event and the full reduced state against an independent
stock restore.
