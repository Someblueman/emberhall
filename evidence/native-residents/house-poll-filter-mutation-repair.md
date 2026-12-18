# Keep catch-up filters out of journal writes

Repair of preserved run `6007d762faff4c0289cbc78e611b1092` (`house-poll-filter-client-repair`).
That run added `--skip-bookkeeping` to the resident client and mailbox (`house/digest.py`, `house/mailbox.py`, `tests/test_digest_command.py`) but set `args.skip_bookkeeping` for every command. `house/__main__.append_command` copies `vars(args)` into event data, so mutation events (`task`, `say`, `rename`, `sleep`, etc.) gained `skip_bookkeeping: false`, breaking replay checks and canonical-data equality.

Fix scoped to this task's files: `house/mailbox.py` now sets `args.skip_bookkeeping` only when `argv[0]` is `read` or `digest`. Read and digest are read-only — they never go through `append_command`, so the flag cannot leak into journal events. All other commands leave the attribute unset; `process()` and `submit()` already guard with `getattr(..., False)` or an `if args.command == "read"` branch.

Preserved filter behavior unchanged:

* `house/digest.py`: `is_bookkeeping_event()` skips only watch-keeper `life` `run-start`/`run-launched`/`run-finish` and watch-keeper `say` telemetry `house-assignment-v1`, `house-home-result-v1`, `house-mailbox-time-v1`, never when `_has_error_signal` is true. `build_digest(skip_bookkeeping=True)` and `slim_lines(skip_bookkeeping=True)` preserve order, gaps, through/latest, and keep failures visible.
* `house/mailbox.py`: `read_skip_bookkeeping()` scans at most `READ_SCAN_LIMIT` (800) per call, keeps non-bookkeeping in order, never skips failures, advances `--after` to `through` even on empty pages, reports `skipped`/`filtered` in slim cursor. `digest_skip_bookkeeping()` builds one-page digest with `skip_bookkeeping=True` and single-head state snapshot. Client `submit()` forwards `--skip-bookkeeping` and slim default of 100 (raw 50) when rewriting a plain read.
* `tests/test_digest_command.py`: `DigestBookkeepingTests` predicates, order/gap preservation, failure retention, unfiltered unchanged, slim parity; `BookkeepingMailboxTests` mailbox `read`/`digest --skip-bookkeeping` with `--raw` and `--slim`, default client slim-100 preservation, and rejection of `--kind` with `--skip-bookkeeping`.

Staged check (same harness as preserved run): 102 entries after start cursor, first slim page scans 101, skips 1 routine assignment, returns 100 including failed `house-home-result-v1` at sequence 9, next command pages correctly with filter retained.

Tests run:

* `python3 -m unittest tests.test_digest_command` — 27 tests, OK.
* Four previously failing suites now pass: `tests.test_mailbox_warm_replay` (passed), `tests.test_project_work` (passed), `tests.test_ready_backlog` (passed), `tests.test_resident_names` (passed); combined `tests.test_mailbox` 13 tests, OK (1 skipped, sandbox name check).
* Foundation log SHA-256 cited per task: `4ddbb280f21acad0c8be473cb97fbd56e4668cdeeb0b7e4ed3409b5fdf3ba95c`.
