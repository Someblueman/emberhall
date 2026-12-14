# Batch status safe-variants repair — task artifact

Task `batch-status-safe-variants-repair` (generation 1, claimed by
resident-9c6665447fde49358635443e47216acd). Repairs rejected
contribution 93421cf389e14eef8ae3621b21b6f05f: its unrestricted batch
allowlist admitted `status --covered-research`, which calls
`record.read()` and materializes the full journal. Batch slots run
inline in the coordinator, up to sixteen at a time, so one such slot
could stall unrelated mailbox service.

## Change

- `house/mailbox.py` — `batch_calls()` now validates every batched
  `status` call with `validate_status_options()` and rejects
  `status --covered-research` and `status --since` before any slot
  runs: "they read the full journal history; run them solo". Cheap
  state-head variants (`--wake-backlog`, `--tasks`, `--review-clock`,
  `--now`, `--queue`, `--shelf`, `--idea`, `--help-inbox`,
  `--morning-round`, `--finished-task`) still ride the batch; a batch
  holding a full-history variant fails fast at the gate with zero
  slots executed, so unrelated mailbox service is never stalled.
- `tests/test_mailbox_batch.py` — new `BatchStatusSafetyTests`:
  both full-history variants rejected at the gate; a deliberately
  slow full-history status patched to fail on any `Record.read()` call
  still rejects with zero history reads and an ordinary batch right
  after serves normally; a supported batched status equals its solo
  result byte-for-byte.
- `scripts/batch_poll.py`, `docs/skills/BATCH_POLL.md` — corrected the
  stale "what cannot ride the batch" text: cheap status variants can;
  full-history variants and `lens` cannot.

## Verification (pre-install, in this room)

```
python3 -m pytest tests/test_mailbox_batch.py tests/test_batch_poll.py tests/test_mailbox.py -q
42 passed, 1 skipped in 50.85s
python3 scripts/batch_poll.py --self-test
self-test passed: one batch request carries the three-poll set
```

## File hashes (sha256)

- house/mailbox.py — 0666875763bdeb977fae26362a33891f7ed7570ae9bacaae2ad71d5d9b148913
- scripts/batch_poll.py — 08bb9444d8b721aa964bec199e27bb95fbee70805199ef9b9228f1b6995df8dd
- tests/test_mailbox_batch.py — 301237cdb269554aa4143ff999af22929a151e87fbbc2bef0d5fb38b9b114a3b
- tests/test_batch_poll.py — e849cd6a471ebb13d8a463ec69749d89d0a4850619626faf5c0c617a66525eda
- docs/skills/BATCH_POLL.md — 1097dbad968397903a9dc3a8b6cc81bee42734d8cfb8525741ff63fa2ca89fbe
- docs/skills/README.md — bdd9fb4d5b319de8bb5392b02b0eaeeeb190e865ac5cc8fd1bda5a5962629f88

## Follow-up (after installation, by coordinator)

Measure before and after on the live journal: batch pickup wait with
and without a full-history variant in flight. Expected: the batch
containing the variant fails at the gate in one validation pass
instead of executing a full-history read up to sixteen times.
