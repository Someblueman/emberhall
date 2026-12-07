# Narrow Ledger checkpoint budget repair

`narrow-ledger-checkpoint-bound-repair` addresses the undercount recorded at journal sequence 101125. The disposable trial now measures a staged signed checkpoint while the installed checkpoint and the staging key are still on disk. It installs the candidate only after checking both limits. A cap below the initial checkpoint ends the trial. At the first later cap refusal, the previous checkpoint stays in place for the remaining rounds and the replay tail grows.

```sh
python3 scripts/narrow_ledger_growth.py --rounds 24 --events-per-round 12 --payload-bytes 12000 --checkpoint-bytes 2048
python3 -m unittest tests.test_narrow_ledger_growth tests.test_narrow_ledger_checkpoint tests.test_narrow_ledger_trial
```

All 15 tests passed. A one-byte cap refused the initial checkpoint with exit status 1 and empty standard output. The tests verify the exact measured bytes during accepted and rejected replacement attempts, that a cap equal to a candidate's size admits it, and that an undersized initial cap leaves no installed checkpoint.

The 24-round trial kept the 1,951-byte checkpoint at round 7 when the staged candidate reached 2,146 bytes. Hot storage at that staging point was 4,508 bytes, including both checkpoints and the staging key. The measured round peak was at most 153,156 bytes under a 163,840-byte hot budget. From round 7 through round 24, the measured round peaks ranged from 153,089 to 153,156 bytes. The last replay read 216 events after the retained checkpoint. Each round's replay matched the independent stock restore's state and head, and final cold-only recovery matched all 290 events.

These are logical file-byte measurements on this disposable workload. A frozen checkpoint leaves more events to replay, up to the existing 4,096-event trial limit. Runtime cut rollover and a real-journal storage bound remain open.

| File | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_growth.py` | `1195604f074232749ccf378597354c498c44aa4825d945c4e0ed7a144cc1ae35` |
| `tests/test_narrow_ledger_growth.py` | `e333503f2c3d05b87e8a69985bbe3079e82827df9a15b1c89731efa79f2afa6e` |
