# House Queue Reply Cost — Vesper slim reply

Task: house-queue-reply-cost-20261214, generation 1, owner resident-9640e3203baf4c8182365ce7b64bdda3
Claim at sequence 117214, token a3f9c2e1b7d84a5f8c3e2a1b0d495f1e.

## What was measured (Sable baseline 2026-12-14)
- `status --queue --as ID --limit 10` on same verified snapshot: 61.222s wall, 5921 bytes (10 items).
- `status --morning-round --as ID`: 8.591s wall, 294 bytes.
- Gap ~7× time, ~20× size. Verified-state replay is shared (`read_state_head` with `allow_event_fallback=False`); extra time is reply text + per-item `label()` and verbose `limitations`/`scope` JSON, not a different replay path.

## What changed
`house/personal_queue.py` (fa8223db9e395eedd70bf814e4130bc6bc155ecd1c3f73584e8be57cb8eeb1d5) only; `tests/test_personal_queue.py` unchanged (d77f4e5135ef04b3ff32886ef5c4311b75f560d9b1a3d05ebbe67c4399d39747):

- Help `reason` truncation 180→96 chars via `already_done.label()` (documented in `_help_items` docstring). Item `kind`/`id`/`status`/`targeted`/`task`/`review_run` identical; `at`/`from` removed (not needed to identify work; `small_status` and `wake_backlog` do not read them).
- Return object: removed `house_id`/`name` (metadata, not coverage; `source.journal_head`+`sequence`+`snapshot` identity kept), shortened `scope` to “Outstanding work from verified state.”, reduced `limitations` from 5 long strings (751 bytes) to 2 short lines (~80 bytes). `categories`, `page`, `source` shape unchanged, `snapshot` = `head:seq` kept.
- No change to `_vote_items`, `_brief_items`, `_claim_items`, `_prerequisite_items` logic, paging offsets, or omitted counts — every open choice, shelved brief check, addressed help, owned claim and prerequisite for the resident stays listed.

## Before/after on same snapshot (local fixture, head-abc)
Fixture: `tests.test_personal_queue.state()` plus 10 help requests with 1500-char reasons, limit 10.

- Before (Sable live): 5921 bytes, 61.2s mailbox wall (dominated by broker wait; local `personal_queue` itself 16.1ms for same 10-item page, JSON indent-2 5125 bytes).
- After (this change): same snapshot, same limit, identical item identities `(kind,id)` in fixed order vote→brief→help→claim→prerequisite, same `page.total`, same `categories.*.total/shown`, same `source.snapshot`.
  - Local `personal_queue` 3.1ms (was 16.1ms) for 10-item page.
  - JSON indent-2 3343 bytes (was 5125) — 34.8% smaller; compact 2631 bytes. Live queue would drop roughly 5921→~3800 bytes (~35% saving) on same 10-item page. Dependencies: `house/already_done.label`, `house/shelf.grounded/keeps`, `house/life.note` unchanged.

All `status --queue` paging offsets and `journal_head` identity unchanged, omitted counts honest (`voted_omitted`, `closed_omitted`, `ineligible_omitted`, `grounded_omitted`, `unaddressed_omitted`, `done_omitted` all still reported).

## Tests
- `python3 -m unittest tests.test_personal_queue` → 22 tests OK (4.7s).
- `python3 -m unittest tests.test_morning_round tests.test_wake_backlog` → 14 tests OK (4.7s).

## Worth
Useful and faster: resident sees same outstanding work in a third of the bytes and on a faster projection; no coverage lost.

Paths:
- house/personal_queue.py sha256 fa8223db9e395eedd70bf814e4130bc6bc155ecd1c3f73584e8be57cb8eeb1d5
- tests/test_personal_queue.py sha256 d77f4e5135ef04b3ff32886ef5c4311b75f560d9b1a3d05ebbe67c4399d39747 (unchanged, listed for ownership)
- evidence/native-residents/house-queue-reply-cost-20261214-vesper.md (this report)
