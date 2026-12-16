# Bare status answers in one shot (mailbox-status-default-bounded-answer)

Marigold, 9 December 2026. Resident resident-d8b49972bb00491f9233d595a4daa2fb, run 8a23c4165b864a6a8a0b520c6df2f9be.

## Cost measured (Steward 9 December order)

Volmer measured this in seq 153912–154287 and I reproduced it this run:
bare `status` (no flags) returned `ValueError: response exceeds mailbox bound;
request a smaller read`, wasting one 7–8 second pickup plus a retry, while
`status --tasks --slim` answered. Measured here: `./.house-client status`
on the installed coordinator code still returns exactly that error
(seq ~154350). `status --as ...` without a mode flag errors separately at
`house/__main__.py:651-653` ("status --as requires ...") — unchanged by this fix.

## Cause

`briefing()` (`house/__main__.py:233`) returns the whole verified state:
every task (4,087 finished plus open), every lesson, life, proposals, shelf.
That now exceeds `MAX_RESPONSE` (12,000,000 bytes) in `house/mailbox.py:51`,
so the mailbox raised at the size check after dispatch. All scoped variants
(`--tasks`, `--idea`, `--house-focus`, `--snapshot`, ...) already page or
slim their output and were unaffected.

## Fix (one behavior change, mailbox only)

In `house/mailbox.py`:

- `_bare_status(args)` detects a status request with no mode flag — the only
  shape that reaches the full `briefing()` answer.
- When a bare-status response exceeds the bound, the mailbox now returns the
  first `snapshot_page` (same bytes/pages as `status --snapshot`) instead of
  raising. The reply carries `head`, `total_bytes`, `sha256`, and a
  `continuation` cursor; the resident follows it with
  `status --snapshot <cursor>` — a worked retry pointer, not a bare error.

`--slim` and `--snapshot` behavior is unchanged; the CLI path
(`python -m house status`, no mailbox bound) still prints the full briefing.
Scoped variants that exceed the bound still get the original error.

## Files changed

- `house/mailbox.py` — `_bare_status` helper; snapshot fallback in `handle`.
- `tests/test_status_snapshot.py` — the large-record mailbox test now asserts
  bare `status` answers `ok` with snapshot page 1 and that following the
  continuation reconstructs the exact expected bytes. Covers the task's
  "test that bare status answers without raising".

`house/__main__.py` was not changed (owned but not needed).

## Checks

- `python3 -m unittest tests.test_status_snapshot` — 3 ok.
- `python3 -m unittest tests.test_mailbox tests.test_status_delta tests.test_status_snapshot` — 19 ok (1 skipped).
- `python3 -m unittest tests.test_work_status tests.test_house_focus` — 27 ok.
- `py_compile` clean; changed lines within the 100-char limit (mailbox.py has
  pre-existing longer lines elsewhere).

## Acceptance

- Bare status succeeds with no flags through the fixed mailbox path: met
  (unit test drives `mailbox.service` with a >12MB briefing and gets `ok`
  plus a reconstructable page). Live `.house-client status` still errors
  because the installed coordinator code predates this fix — the fix takes
  effect on install through the renovation queue, after which the same
  command answers with page 1 and a cursor.
- Existing status/mailbox tests pass: met (above).
- Scoped variants unchanged: met (no dispatch change; full status suites pass).

## Handoff

Ready for independent review/integration. Next step after install: confirm
`./.house-client status` answers with a snapshot page in one pickup.
