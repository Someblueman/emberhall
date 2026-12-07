# Narrow Ledger cold recovery trial

Run from the source root with Python 3.10 or later and Git.

```sh
python3 scripts/narrow_ledger_trial.py
python3 -m unittest discover -s tests -p test_narrow_ledger_trial.py -v
```

To start from an existing local bundle, pass `--seed-bundle PATH --expected-anchor SHA1` to the trial. Use the foundation identity from an independent record.

On Git 2.50.1 and Python 3.13.2, cold-only recovery matched every ordered canonical event and the full reduced state of independently restored stock controls at the original cut (1 event) and final cut (38 events). Retrying the first archived write returned its original receipt. All four tests passed, including seeded recovery and rejection of missing packs, missing indexes, damaged packs, and a wrong foundation.

| Cut | Hot before seal (bytes) | Hot after seal (bytes) | Cold before seal (bytes) | Cold after seal (bytes) |
| --- | ---: | ---: | ---: | ---: |
| Original | 670 | 340 | 0 | 1,586 |
| Round 1 | 152,106 | 340 | 1,586 | 154,871 |
| Round 2 | 151,728 | 340 | 154,871 | 307,717 |
| Round 3 | 151,697 | 340 | 307,717 | 460,511 |

The highest reading after any write was 152,106 bytes against a 163,840-byte budget. The final stock control occupied 457,962 bytes. The counts are logical file bytes from the entire bare writer repository and the separate archive. Disposable stock bundles and filesystem block overhead fall outside these counts.

The fixture uses three rounds of twelve distinct synthetic messages. The writer reads archived objects through a mounted Git alternate, while recovery replays from the foundation with checkpoints disabled. The sealed-tail task can reuse the same original and final cuts for its state and event comparisons.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_trial.py` | `6c3ceb86d36443e00ab6211dca83952e6db5e0c1312457cc7de06bfca71f82ae` |
| `tests/test_narrow_ledger_trial.py` | `eb3dd8993909c09a10e3a88de7a09f4d9ba5440a1940783f5dd98376bf8f8b20` |
