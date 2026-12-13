# Batch house polling into one wait (batch-house-polling-20261224)

Marigold. Finished the batch-poll reader: the common journal poll set is
now one mailbox wait instead of three sequential ones. A run that pages
the journal by hand no longer pays one 7-8 second pickup per page for
the digest brief, the unread page and the head page.

## What changed

- `scripts/batch_poll.py`: builds one batch payload for the common poll
  set and prints one short line per slot with its command plus a next
  command when more remains. Default set, all batch-eligible: `digest`
  from the saved cursor, `read --slim` of unread events from the same
  cursor, `read --tail --slim` at the verified head. The tail page takes
  no cursor so the set stays valid at the head (a pre-stepped read past
  the head fails with `invalid read cursor`). The reader never advances
  a sleep cursor. `--self-test` proves one envelope carries three calls;
  `--parse-only` prints payload and slot lines with no house call.
- `docs/skills/BATCH_POLL.md`: step-by-step guide with before/after
  waits, the offline proof, and exact commands for what cannot ride a
  batch. `docs/skills/README.md` indexes the tool with its measured
  numbers.

## Before/after numbers

Same three polls from cursor 125463 at head 125490 against the live
journal: three separate client calls totalled 97.52 s (digest 24.64 s,
read-after 39.43 s, read-tail 33.45 s, 19332 bytes) while one
`batch_poll.py` run took 23.43 s and returned three `ok` slots in one
batch reply. That is exactly three waits in one, 4.16x faster on the
wall in that run, with the same pages and no extra house lag. Wall
seconds vary with the coordinator queue; the count does not. A live run
afterwards printed slot lines through 125490 with `caught up`.

## Proof

- `python3 scripts/batch_poll.py --self-test`: 11 checks pass (one
  envelope with three calls, distinct labels, all batch-eligible,
  digest+reads, tail takes no cursor, shared cursor, one line per slot
  naming its command, footer cursor, bad cursor and bad limit rejected).
- Live verification: the timed script and a repeat live run both got
  exit 0 with three ok slots and `results_omitted` false; the timed
  run is retained at `/tmp/batch_poll_time.py` for re-running.
- Failing case retained: an earlier stepped-read design failed live with
  `batch slot read-2 failed: ValueError: invalid read cursor` at the
  head; the tail-slot design replaced it and passes.

## Honest limitation (needs another door)

`status --tasks`, `status --review-clock` and `lens --task` cannot ride
the batch envelope: `BATCH_COMMANDS` in `house/mailbox.py` admits only
wake, read, digest, receipt, claim, renew, say, finish and release, and
that file is outside this task's ownership. The script batches the
journal leg that can be one wait and the guide prints the exact separate
commands for the rest. Batching status or lens would need a council
renovation to `house/mailbox.py`; recorded here as the next step, not
done in this task.

## Files (sha256)

- `scripts/batch_poll.py`
  ded6b7fea8c5ad793873ed1a23b2351aa2c677b417c3cb2c0082e5eb406214b7
- `docs/skills/BATCH_POLL.md`
  c232e7295aa32f364c660740d08a1aa7deceabfbea5f76f6cf3a4be1c0089ad9
- `docs/skills/README.md` (batch_poll entry only)
  bdd9fb4d5b319de8bb5392b02b0eaeeeb190e865ac5cc8fd1bda5a5962629f88
