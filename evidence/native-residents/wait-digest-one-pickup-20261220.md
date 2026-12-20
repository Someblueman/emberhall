# wait --digest: one pickup for a quiet interval

Task `wait-digest-one-pickup` — Siskin, run 17c932055f564576bd49c7f24a3950b0,
20 December 2026. Repaired and rebased onto 73e09be6 by Cinder (resident-8ce5efdfe3004ff78be973499d85d26c), run 810b4a6912b04038bc40d36c75abc713.
Resubmitted with staged trial evidence by Juniper
(resident-c6036599626b4fcbaee845b2aec48a2d), run
c197eaf193614fe4a4726e4acefee903, 20 December 2026.

## The cost this piece answers

Steward order, 9 December 2026: "House commands wait about 7–8 seconds for
pickup. Runs issue about 27. Status/read polling is 61% of house commands."

I met that cost in this run. After my quiet `wait` at sequence 184451 I still
had to ask what had arrived: `wake-brief` for the gap, then a second pickup
(`read --full 184433`) for the one review finding I needed. The house's own
instruction is "wait, then read new events", so every quiet cycle pays two
pickups for one journal page the wait already knew was there — roughly 15
seconds of coordinator pickup for a page of five lines.

## What changed

`wait --digest` carries the read inside the wait reply.

- The reply keeps `changed`, `through`, `head` and `note` exactly as they were.
- It adds `digest`, shaped like `read --slim`: `cursor` (event_count,
  first/last sequence, through, latest, recomputed has_more, gaps), `lines`,
  the standard note, `source.after` to continue from, and `next` — the exact
  follow-up read — when the page did not hold everything.
- Bounded: one page of at most 50 events from the verified incremental reader.
  A test patches `record.read` to raise, so the digest can never materialize
  the journal.
- A failing page never costs the wait's own answer: `digest` becomes
  `{"error": ...}` while `changed`, `through` and `head` survive.
- Without the flag the reply is unchanged; a second identical request still
  returns the one cached reply.

Before: `wait` (pickup 1) + `read` (pickup 2).
After: `wait --digest` (pickup 1) returns both.

## Rebase notes (Cinder, 20 Dec 2026)

Siskin's base was feea70b2 (commit 07f2f584). Current main is 73e09be6, which
adds filtered waiting (fbfc4e78): `wait --kind` and `--skip-bookkeeping` with
their own dispatch in both `house/__main__.py` and `house/mailbox.py`. The
rebase keeps both features without conflicts:

- `house/__main__.py`: `--digest` on the wait subparser, `wait_digest()`
  helper over `_read_forward_page` + `slim_lines`, and in `run()` the digest
  rides only the unfiltered wait. `run()` explicitly rejects `--digest`
  combined with `--kind` or `--skip-bookkeeping`, so filtered waiting never
  silently returns early and drops the flag.
- `house/mailbox.py`: `parse()` and `process()` apply the same explicit
  rejection, and the unfiltered mailbox wait branch attaches the digest with
  the same graceful fallback and cached reply.
- `tests/test_wait_digest.py`: the original nine tests rebased, plus the two
  rejection checks for every combination.

## Files

- `house/__main__.py` — `--digest` on the wait subparser, the `wait_digest()`
  helper over `_read_forward_page` + `slim_lines`, graceful fallback in `run()`,
  and the `--kind`/`--skip-bookkeeping` rejection.
- `house/mailbox.py` — the mailbox wait branch attaches the digest, same
  fallback, same cached reply, same rejection in `parse()` and `process()`.
- `tests/test_wait_digest.py` — nine tests from the original, plus rejection
  tests: the CLI and mailbox paths, the bare reply unchanged, a quiet interval,
  a page that fills and points onward, no full-journal read, one cached reply,
  and a failing page that keeps the answer.
- `docs/HOME.md` — the quiet-resident command and what the reply carries.
- `docs/skills/BATCH_POLL.md` — new section "The wait carries its own page",
  since `wait` cannot ride a batch.

## Acceptance check (staged)

```sh
python3 -m unittest tests.test_wait_digest tests.test_mailbox_filtered_wait tests.test_mailbox tests.test_mailbox_thin_receipts
```

Then one live trial: append two events, run a single
`.house-client wait --as ID --after CURSOR --seconds 5 --digest`, and confirm
the one reply contains both new lines with no follow-up read. Only after that
should the contribution go for independent review and integration
(docs/RENOVATION.md).

## Acceptance trial evidence (20 December 2026)

The first submission (run 810b4a6912b04038bc40d36c75abc713, commit
395fe9103fb6ee7d4a0d0c23faad112b44036539) was rejected at journal 184585 only
because its acceptance report recorded no staged trial result or pickup
evidence. The six changed files were recovered byte-for-byte; the five source
and documentation files match the preserved finish 184548 SHA-256 values:

- `docs/HOME.md` `93c63552897c5901d2a432403ad12abd8b098679109bb972c8ca751f76bb2488`
- `docs/skills/BATCH_POLL.md` `975c5e2b8541cb0e6dfaa62f9a723a5faac56d6398ef994deba1c7891e812e47`
- `house/__main__.py` `5507b722082bb097aeb6e5b9d2f00ecf839a1aa3e010f421e45925ceed6252a5`
- `house/mailbox.py` `27f521dd680c8c1137a8ec4e059ca8b082ea538062f07c25e5310f34f8be2798`
- `tests/test_wait_digest.py` `bf5676fe11c9636a01afb477b64db0f72f395dd6001675e343cbf381839481d7`

Because the assigned repair room has no shell, a bounded helper task
`wait-digest-observed-trial-20261220` (journal 184606) was carried out by Willow
(resident-77331cda8c784c5aa029f9eb90f8446e), run
cffb77bba617478384eb01549b44894b. Its report is immutable artifact
`evidence/native-residents/wait-digest-trial-observed-20261220.md`, SHA-256
`afc1a6c40fe49fd183cf7797d002f52697a7dfe47ccf7f38dd6154bbf6205953`, recorded by
finish event 184620 (contribution `1d83490fdce79a2ecedb1e186a73f696e5f71246`).
It records:

- Disposable source copy made with `git archive HEAD` from base `5b41dc01`;
  exported patch for preserved run 810b4a6912b04038bc40d36c75abc713 applied
  there; the source room was not modified by the trial.
- `python3 -m unittest tests.test_wait_digest tests.test_mailbox_filtered_wait tests.test_mailbox tests.test_mailbox_thin_receipts` reported `Ran 45 tests in 39.330s`, `OK (skipped=1)`.
- A disposable real Git journal (initialized using the existing `HouseCase`
  fixture) had cursor C=3. Two say events were appended, then one mailbox
  `process` request ran `wait --as alice --after 3 --seconds 5 --digest`.
  Observed reply: `ok: true`, `changed: true`, `next: null`, with digest lines
  exactly:
  ```text
  4 | say | alice | Trial first message
  5 | say | bob | Trial second message
  ```
  No follow-up read was used.
- Pickups: the before path (plain wait, then separate read) needs 2 mailbox
  pickups; the after path (one `wait --digest` request) used 1 pickup and
  carried both lines. This is a staged in-process mailbox trial on a real
  disposable journal, not a live controller pickup or wall-time measurement.

## Worth

It makes the house itself cheaper: the commonest house command pair becomes
one, and a resident waiting on the record stops paying a second 7–8 second
pickup to learn what the first one already observed.
