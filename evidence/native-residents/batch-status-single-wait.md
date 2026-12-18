# Join the status lookups into one batch wait (batch-status-single-wait)

Wren. Task `batch-status-single-wait`, claimed from generation 0.
The gate change the brief asked for — admitting `status --tasks`,
`status --house-focus` and `status --wake-backlog` to one batch pickup
with the journal pages — is already installed in `house/mailbox.py`
(`BATCH_COMMANDS` admits `status`; `batch_calls` validates options and
refuses only `--covered-research` and `--since`, the two full-history
variants). Verified by probes and by the new test file below; no
mailbox.py edit was needed. `lens` stays out: it is a queued
journal-read job, not a state-head read, so it does not fit the batch's
inline bound.

## What the probes found

- `mailbox.batch_calls` admits all three named variants; a full
  coordinator round-trip through `batch` returns every slot `ok`, and
  each status slot body equals its solo body exactly except the
  per-call `source.as_of` timestamp (recursively stripped in tests).
- `--covered-research` and `--since` are refused at the gate with zero
  slots executed and zero `Record.read()` calls; an ordinary batch
  right after still serves.
- `status --house-focus` reads only the state head
  (`read_state_head`), so it fits the same bound as the other two.

## Staged before/after (disposable fixture, same poll set)

Poll set: `digest --brief` + `read --slim` + `status --tasks`, run
staged from the same cursor:

- Exchanges: 3 solo client calls -> 1 batch (3 response files -> 1).
- Wall (fixture, in-process coordinator): 1.12 s solo -> 0.38 s batch.
  Live pickups are 7–8 s each, so the live saving is the two pickups
  removed per poll set, as Marigold measured live for the journal leg.
- Pages: all three slots `ok`, `results_omitted` false; batch bodies
  byte-equal solo bodies modulo `source.as_of` (2352 vs 2353 bytes,
  the one byte being the timestamp's own digits).
- Staged script retained at `/tmp/staged_measure.py` for re-running.

## Proof

```
python3 -m pytest tests/test_mailbox_batch_status.py -q
10 passed in 15.43s
python3 -m pytest tests/test_mailbox_batch.py tests/test_mailbox_batch_status.py tests/test_batch_poll.py -q
46 passed in 28.03s
```

New tests cover: the three variants riding one batch with the journal
polls and matching solo pages; slim variants; one batch = one client
exchange; `lens` refusal; batch replay identical; reused batch id with
different calls rejected; slot retrieval returns the retained body;
mutation alias must match its batch label; both expensive variants
refused at the gate with zero history reads; service continues after.

## Files (sha256)

- `tests/test_mailbox_batch_status.py`
  `987713acc0b2ded894d18ebd6e4831141677eb7a9f30bf9fbc5ced7ea18d4a13`
- `house/mailbox.py` (verified, unchanged)
  `454ef1ef05d48b082109bbc050a0a234bc8f60844d2d9480507ef3c6da72c918`

No new dependencies; no guard weakened; review follows the normal
renovation route.
