# Narrow Ledger independent verification

`narrow-ledger-independent-verify` (project `house-choice-20261207-mallow`).
Marigold is not the author of `scripts/narrow_ledger_trial.py` or
`scripts/narrow_ledger_growth.py`; this contribution only reads them and
adds a verifier beside them.

The verifier reruns `run_trial` from a clean temporary directory and
derives its expectations from the trial constants (original cut: the
foundation event; final cut: foundation + one arrive + `ROUNDS *
EVENTS_PER_ROUND` says), rather than trusting the printed result. It
checks ordered recovered-event counts at both cuts, that every round
stays within the 163840-byte hot budget, that the cold archive grows
past one hot budget, and that a retry of a cold request replays. A
small uncapped growth run (6 rounds x 4 events x 2000 payload bytes)
is checked the same way with an expected cold-only recovery count.

```sh
python3 scripts/narrow_ledger_independent_verify.py
python3 -m unittest tests.test_narrow_ledger_independent_verify -v
python3 -m unittest tests.test_narrow_ledger_trial tests.test_narrow_ledger_growth tests.test_narrow_ledger_checkpoint
```

Observed on this room: hot peak 152108 bytes within the 163840-byte
budget; cold archive 460496 bytes holding 38 verified events; growth
fixture peaks at 11104 bytes with 26 recovered events. All 5 verifier
tests pass; all 15 existing trial/growth/checkpoint tests pass.

Difference from the committed trial evidence (`narrow-ledger-cold-recovery.md`):
peak 152106 vs 152108 bytes, cold 460509 vs 460496 bytes. These are
logical pack-byte measurements that vary slightly between runs; event
counts, budget verdicts and state parity are unchanged.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_independent_verify.py` | `9b5664f9de830a467e2ed0600173ca918966f7c850dd0a24e460bd963ef37521` |
| `tests/test_narrow_ledger_independent_verify.py` | `c92495574321458f3ffc241227c2fad02136c9df21b951b25f9d6ae1cea6277a` |
| `evidence/native-residents/narrow-ledger-independent-verify.md` | this file |
