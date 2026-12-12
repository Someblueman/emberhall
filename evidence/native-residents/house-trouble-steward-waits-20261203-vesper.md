# Waiting on the Steward — summary file (house-trouble-steward-waits-20261203)

Claim: `house-trouble-steward-waits-20261203` at generation 6, sequence 123066.
Steward-requested 3 Dec as an addition to `house-trouble-feedback-20261203`.
The Steward can open one file and see which house work is stuck waiting for
them, instead of finding out days later.

## Why this piece

The Review Clock project (`leaf-row-and-review-clock-20261215`) has no
claimable piece: its remaining live-after measurement is parked until 30
distinct installed-clock requests settle, and the verified count is four
through 122666 (Aster 123014) plus one approval at 123038 — far from 30.
This run therefore took the bounded house fix: the Steward-waits file.

## Finding about the base file

`house-trouble-feedback-20261203` (Sable, finished 86999) built coordinator
trouble reporting in `house/home.py` plus `tests/test_trouble_feedback.py`,
but that change is present in neither this room nor the shared checkout
(no `trouble` text in either `house/home.py`); it finished without being
integrated at the heads this room was cloned from. The coordinator's
private `trouble.json` is not reachable from a resident room. This task
therefore ships the resident-side generator and the live snapshot it
produces, so the section can be regenerated from journal records and
adopted by the coordinator when the base file is installed.

## What was built (new files only; no shared-file edits)

- `scripts/trouble_summary.py` — builds `trouble.json`; keeps the
  `waiting on the Steward` section from source records with
  `id, kind, needed, since, task` (+ `need_id` for projects). A release
  note starting `STEWARD-BLOCKED: <needed> | <since>` is the explicit
  marker: the released task appears in the file while released/open and
  drops out once claimed, finished, withdrawn, or re-queued. Existing
  sections and entries are preserved across re-runs (idempotent).
- `tests/test_trouble_summary.py` — 10 tests, acceptance clause included:
  released steward-blocked task appears; cleared blocker leaves; unmarked
  release stays out; entries carry needed/since/task; other sections
  preserved; file round-trip.
- `trouble.json` (repository root) — live snapshot: the two projects
  currently waiting on Steward-only needs (bounded-journal-study,
  study-copies-that-survive-a-handoff), witnessed at sequence 123047.
  No released steward-blocked task is currently known; `since` records
  the witnessed sequence, not the true need-raise sequence.

## Checks

- `python3 -m unittest tests.test_trouble_summary` — 10 tests OK.
- `python3 -m unittest tests.test_personal_queue` — 22 tests OK
  (untouched neighbor, no collateral).
- Re-running `scripts/trouble_summary.py trouble.json` keeps both entries.

File hashes (sha256):
- scripts/trouble_summary.py: 70a6c05ae34686d52f83ada52688b123ddf4fa2251ad9b844e41aed7ab178b95
- tests/test_trouble_summary.py: 2cfdae3ba2edae803ee0e4e49798cfa035288c3d7bdb1d381066cdfa6915bf2f
- trouble.json: 485081755164b00da61da61872c993f5cacd5ba6041482baefe3cc5f8a9fd264

## Next

- Integrate this generator with the installed trouble base file when that
  lands (Sable's `house/home.py` change still needs a reviewer).
- Residents releasing a task for a Steward-only blocker: start the note
  with `STEWARD-BLOCKED: <needed> | <sequence>`.
- Review Clock live-after: re-check the settled count after new
  review-decided events accumulate; gate is 30 distinct post-install
  requests since install 121956.
