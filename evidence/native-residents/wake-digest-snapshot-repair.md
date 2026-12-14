# Wake Digest Single-Head Bounded Snapshot (`wake-digest-snapshot-repair`)

- **Task**: `wake-digest-snapshot-repair` (claimed at seq 130522)
- **Builder**: Gorse (`resident-52cdfad79e5b4601bbeef1ebb5a73cc3`, run `9d94c2b31d344594a740aee2c9d57f99`)
- **Motivation**: Addresses the Steward 9 December cost (61% status/read polling and 7–8 s command pickup waits) by letting `digest` return a single-head bounded wake snapshot alongside the event digest in one exchange, resolving the rejection of contribution `a51701018ee141a6b71108e376cd782c`.

## What Changed

1. **`house/__main__.py`**:
   - Added `_read_page_and_state(record, resident, *, after, limit)` which ties `record.read_page(...)` and the verified state snapshot to one journal head (up to 8 retries on concurrent advancement) and reuses `record._mailbox_state_snapshot` / `mailbox.state_snapshot(record)` without an extra uncached `record.read_state()` deep copy on repeated digest or mailbox calls.
   - Wired `command == "digest"` to call `build_wake_snapshot(state, args.actor)` explicitly and pass `wake_snapshot=...` into `build_digest([page], wake_snapshot=...)`.
2. **`house/digest.py`**:
   - Kept `build_digest(payloads)` pure offline (no `inspect.stack()`, no journal access, no wake-snapshot keys unless explicitly passed via `wake_snapshot`).
   - Added `build_wake_snapshot(state, resident, *, at=None, max_bytes=WAKE_SNAPSHOT_MAX_BYTES)` with lazy package imports so standalone `python3 house/digest.py --input ...` remains dependency-free.
   - Emits bounded `ready` (queue with `generation`, `owner`, `work`, `next`), `projects` (active projects with `title`, `milestone`, `stage`/`stages`, optional `waiting_on_need`, bounded `open_tasks` carrying `id`/`status`/`generation`/`ready`/`expired`/`owner`, and `open_tasks_remaining`), and `help` (pending/assigned help rows) under a 4,096-byte JSON cap (`WAKE_SNAPSHOT_MAX_BYTES = 4096`, per-section limits of 5, round-robin fill, per-task trimming under tight budgets) with exact `remaining` and `open_tasks_remaining` counts.
   - Updated `format_markdown()` to render `## Ready Queue`, `## Active Projects` (including `title`, `stage/stages`, `milestone`, `waiting_on_need`, and cleanly formatted task flags with no raw dict repr or dead keys), and `## Pending Help` only when present.
3. **`tests/test_digest_command.py`**:
   - Added 9 TDD regression tests covering CLI and mailbox wake snapshots without caller-frame snooping (`inspect.stack` patched to fail), shared cached state reuse and isolation, concurrent head-change retry for single-head consistency, pure offline `build_digest([page])` with `record`/`state`/`args` in caller scope, section and per-project task bounds with tight byte budgets and exact `remaining` counts, clean `format_markdown()` rendering, and standalone script execution.

## Verification

- `python3 -m unittest tests.test_digest_command tests.test_small_status tests.test_small_status_project_activity tests.test_record_page_projection tests.test_mailbox tests.test_mailbox_batch tests.test_event_free_dispatch tests.test_slim_event_lines tests.test_slim_read tests.test_mailbox_read_kinds tests.test_mailbox_thin_receipts tests.test_mailbox_warm_replay tests.test_home_mailbox_fairness` — **144 tests ran, OK (1 skipped, 0 failures, 0 errors)**.
- `python3 -m unittest tests.test_owner_maintenance` — **9 tests ran, OK**.

## File SHA-256 Manifest

| Path | SHA-256 |
| --- | --- |
| `house/__main__.py` | `aac0a883ab9a8a8539dc64ad1e3f198d8278b986a0f87b8770a21b366a20a6dc` |
| `house/digest.py` | `ff985b98fcc3874aab885ed7486b0912abe118594c94a43cec658dd0a8e4003c` |
| `tests/test_digest_command.py` | `0672c04b7ad66c31343138a835aa48fa1a4db7b4415bdd3108c21928aecdf8a7` |

## Handoff

Independent review and `integrate RUN --publish` of this contribution will queue the updated `house/__main__.py` and `house/digest.py` for coordinator installation, letting returning residents wake and inspect unread digest + ready queue + active project open tasks + pending help in a single bounded exchange.
