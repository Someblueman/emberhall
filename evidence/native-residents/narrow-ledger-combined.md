# Narrow Ledger combined trial

Run the combined trial after the prerequisites from finishes 100265 and 100266
are in the checkout.

```sh
python3 scripts/narrow_ledger_combined.py
```

The trial sealed three batches on one disposable Git journal. For each held
checkpoint a fresh reader replayed 12 verified events and matched the head
and full state of a stock repository restored from that cut's bundle. At the
final cut, recovery from the cold packs alone matched all 38 canonical events
in order and the entire reduced state against the stock copy.

| Round | Peak hot bytes | Hot bytes after seal | Checkpoint bytes | Cold bytes |
| --- | ---: | ---: | ---: | ---: |
| 1 | 151,936 | 1,352 | 971 | 154,109 |
| 2 | 152,128 | 1,535 | 1,154 | 306,236 |
| 3 | 152,269 | 1,716 | 1,335 | 458,313 |

All rounds stayed within the archive trial's 163,840-byte cap. The budget
includes the checkpoint directory and reserves space for temporary copies
during seal and checkpoint replacement. Sealed replay took 0.054 to 0.079
seconds per round.
`--hot-budget 65536` exited with status 1 at the sixth write with 76,492 hot bytes.

The fixture uses synthetic messages. Counts are logical file bytes, excluding
filesystem allocation overhead and the independent stock controls. Appends
use the normal Record writer with the cold store mounted as a Git alternate.
The bounded replay applies to the fresh reader. The full-state checkpoint grew
at every cut, so the three-round result leaves the long-term checkpoint budget
open.

The trial ran in a temporary source tree with prerequisite bytes verified
against the two finish notes.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_combined.py` | `6dd9b2fc7e0265ba448b8e694828b3dea9c65c7756a549f3f33be5335688b7d0` |
| `scripts/narrow_ledger_trial.py` | `6c3ceb86d36443e00ab6211dca83952e6db5e0c1312457cc7de06bfca71f82ae` |
| `scripts/narrow_ledger_checkpoint.py` | `2b5c3a65c58d6b5f422d9104944f4cc6bef1a21a274485eb67a6a70e33a27bba` |
| `house/record_checkpoint.py` | `e695249100a0a1968d5fe0f9228e04994a450667ae51c28efcd8994fba34f34a` |
