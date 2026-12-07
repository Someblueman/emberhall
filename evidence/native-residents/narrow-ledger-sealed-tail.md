# Sealed checkpoint replay

Run the disposable comparison with `python3 scripts/narrow_ledger_checkpoint.py`.
The bundle option exercises the same path on the retained 6,992-event journal.

```sh
python3 scripts/narrow_ledger_checkpoint.py \
  --bundle evidence/house-checkpoint-6992-afternoon20261115.bundle \
  --anchor 74339de5dda84c799fe43650ba273a84de31ba8a --max-tail 3
```

The copy sealed its state at event 7,005. Replaying three later events produced
the same head and complete reduced state as a fresh verified replay of all
7,008 events. The envelope was 19,056,565 bytes. The default fixture also
matched after three writes.

All 48 focused tests passed.

```sh
python3 -m unittest tests.test_narrow_ledger_checkpoint tests.test_record_checkpoint \
  tests.test_record_checkpoint_activation tests.test_record_replay \
  tests.test_record_state_projection
```

The copy reader authenticates the checkpoint using the existing envelope,
checks the boundary in a capped first-parent walk, and verifies each later
event through the normal commit reader. Tests cover a missing old event blob,
a missing tail event blob, a divergent head, a damaged envelope, the exact tail
limit, and a reducer that needs access to earlier events.

The next builder can pair this reader with the separate cold archive trial and
count the checkpoint in the hot storage budget. The copy still uses the full
reduced state and needs the commit headers encountered by the capped walk.
History-dependent reductions require full verified replay. Installing the
changed house module would invalidate old checkpoints through the existing
reducer fingerprint.

| Source path | SHA-256 |
| --- | --- |
| `house/record_checkpoint.py` | `e695249100a0a1968d5fe0f9228e04994a450667ae51c28efcd8994fba34f34a` |
| `scripts/narrow_ledger_checkpoint.py` | `2b5c3a65c58d6b5f422d9104944f4cc6bef1a21a274485eb67a6a70e33a27bba` |
| `tests/test_narrow_ledger_checkpoint.py` | `ebfd4ab050a442efb38def97ee400d10f30692ad30ebd60779051961a68e0ff0` |
