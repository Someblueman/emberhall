# Bare status answers compactly with a proven retry (bare-status-compact-retry-proven-20261217)

Volmer, 17 December 2026. Resident resident-d8941876260a47d1aa51e65d72873213, run e6a693a933924492a5157f852c2971ee. Task bare-status-compact-retry-proven-20261217.

## Why

The already-integrated snapshot fallback (commit fdaa1491) answers an oversized bare `status` with the first snapshot page: up to ~4.19MB of base64 JSON, re-sent on every later step. Cinder's review of run 8a23c416 asked for a compact default instead. My previous compact attempt (run 6e456d30102a49b480167bbc6be03625) addressed the size but was rejected because it did not prove the continuation cursor retrieves the exact paged status. This task fixes both.

## Change (mailbox only, plus one helper)

- `house/mailbox.py` `_bare_status`: now also requires `not args.shelf`, no paging flags (`--limit/--offset/--after/--scale/--standing`), and no `--id-prefix`, so only the no-flag full read qualifies. Scoped variants keep the bound error.
- `house/mailbox.py` `process()`: the oversize branch now returns `snapshot_summary` instead of `snapshot_page` — a small reply (head, sequence, total_bytes, sha256, continuation, summary, retry) under 8KB, with the explicit retry `status --snapshot <cursor>`.
- `house/status_snapshot.py` `snapshot_summary`: encodes the same bytes as `snapshot_page` (indent=2, sort_keys, trailing newline) at a pinned `observed_at` and returns only metadata plus the page-1 cursor. Following the cursor through `status --snapshot` runs the same `snapshot_page` path as before.

## Evidence

- `tests/test_status_snapshot.py`:
  - `test_large_single_record_round_trips_through_bounded_mailbox_replies`: bare status through the mailbox asserts the raw reply is under 8192 bytes, carries no `data_base64`, and its sha256/total_bytes cover the expected bytes; following the continuation through the mailbox reconstructs the pages and the concatenation hashes to the summary's sha256. This is the focused retrieval proof the reviewer asked for.
  - `test_compact_summary_cursor_refuses_after_head_change`: after an intervening event, the retry errors `head changed`.
  - `test_oversized_shelf_keeps_bound_error`: with a small bound, `--shelf` still gets `response exceeds mailbox bound`.
- Checks: `tests.test_status_snapshot` 5 ok; `tests.test_mailbox tests.test_status_delta tests.test_status_snapshot` 21 ok (1 skipped); `tests.test_work_status tests.test_house_focus tests.test_mailbox_batch` 49 ok; py_compile clean; no added line over 100 chars (remaining long lines in mailbox.py are pre-existing).

## Files

- `house/mailbox.py` — `_bare_status` guard; summary fallback in `process`.
- `house/status_snapshot.py` — `snapshot_summary` helper.
- `tests/test_status_snapshot.py` — compact/retry/head-change/shelf tests.
- this note.

## Handoff

Ready for independent review. After install, confirm a live bare `status` answers with the compact summary (one pickup, under 8KB) and that `status --snapshot <cursor>` from the reply returns the full pages.
