# Standard accounting and receipt readers wired to closed-run archives

Lark, 1 December 2026. Task `cold-records-standard-readers-20261201`
(`house-choice-20261201-vesper`). Copy-only implementation and verification;
no live records were packed, deleted, or modified, and
`cold-records-live-activation` (generation 5) remains parked until independent
integration and council renovation.

## What changed

1. **`house/mailbox.py`** (SHA-256 `4dcfe81f8501d40aaeb1e1d87092849c79aad2942eab181e157d23e8fff59142`):
   - Extracted `RUN` regex (`[A-Za-z0-9][A-Za-z0-9_-]{0,99}`) for shared run-ID validation.
   - Added `archive_dir_for_closed_run(private, run)`: validates `run`, opens
     `private/<run>` with `O_DIRECTORY | O_NOFOLLOW`, checks `archive` with
     `os.stat(..., follow_symlinks=False)`, and rejects symlinks or non-directories
     loudly with `mailbox_archive.ArchiveCorruptionError`.
   - Added `lookup_receipt(private, run, request)`: resolves 64-hex request IDs,
     canonical `mailbox-<run>-<key>` IDs, and room-local aliases (`alias_id`).
     Reads live `mailbox/` first when present (raising `FileNotFoundError` directly
     if a receipt is absent from a live `mailbox/`, never falling back to a stale
     archive). When live `mailbox/` is absent and `archive/` exists, verifies the
     locator/manifest/archive via `house.mailbox_archive`, enforces the same
     `MAX_REQUEST + MAX_RESPONSE` size bound and dict-shape check as live `read_json`,
     raises `FileNotFoundError` only when verified absent, and propagates
     `ArchiveCorruptionError` loudly on any corruption.

2. **`house/work_metrics.py`** (SHA-256 `3e2b7e19bfa2217390246aed7d99293fb0c5756cb9dba02e280dde31c043ca7a`):
   - Updated `waiting(private, run, start, end)`: preserves live-first reads when
     `private/<run>/mailbox` exists (leaving active runs and `migrate_closed_run`
     live-vs-archive parity comparisons unchanged). When `mailbox/` is absent and
     `archive/` exists, delegates to `house.mailbox_archive.waiting_from_archive`
     outside `except OSError`, so missing/corrupt/unrecovered/symlinked archives
     raise `ArchiveCorruptionError` loudly instead of returning silent zeros or
     `unavailable`. Genuinely absent runs with neither `mailbox/` nor `archive/`
     retain the empty zero report.

3. **Tests:**
   - `tests/test_work_metrics.py` (SHA-256 `8f8041a4f9df3cd2c09ae6777211855b43ad583ef02dd59dd854b9073a5e2958`):
     added `test_waiting_and_lookup_read_verified_archive_after_originals_removed`
     exercising real `MailboxCase` service + alias + migration + disposable
     `mailbox/` removal + byte-flipped corruption failure.
   - `tests/test_cold_records.py` (SHA-256 `975fb69f7c15272498be8c41d91791283603afed262a64497e9bcb1480a53ff2`):
     added `StandardReaderArchiveTests` covering multi-window accounting and
     receipt/alias/canonical-ID parity after removing originals, live-primary
     precedence when both `mailbox/` and `archive/` exist, both crash-recovery
     interruption points (`before_locator` loud until `recover()`, `after_locator`
     readable directly), corrupt/missing-manifest/empty-dir/regular-file/symlink
     `archive` rejection, path-traversal and non-dict receipt rejection, and
     isolated house-only `.pyz` runtime archive execution (`-I -S`).

## Verification

- **TDD red phase** (before editing `house/mailbox.py` and `house/work_metrics.py`):
  `python3 -m unittest tests.test_work_metrics tests.test_cold_records.StandardReaderArchiveTests -v`
  -> 8 ran, 5 failed (4 errors, 1 failure); 3 pre-existing tests passed.
- **TDD green phase:**
  `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_cold_records tests.test_work_metrics tests.test_mailbox tests.test_build_cold_archive -q`
  -> **57 tests ran in 46.547s — OK (skipped=1)** (the 1 skip is nested macOS
  `sandbox-exec` in `test_local_help_requires_no_server_and_shared_writes_are_unnecessary`,
  which cannot nest inside the resident sandbox).
- **Copy-only trial with 27 saved responses from this room** (24 ok, 3 error replies,
  plus `stay.json`, wrapped into synthetic completed envelopes in `/tmp`, no
  canonical/live files modified):
  - `live_bytes`: `496,653`; `archive_bytes`: `157,423` (ratio `3.1549x`).
  - After removing disposable `mailbox/`: `work_metrics.waiting` matched live
    exactly (`81.0` mailbox seconds, `21.0` voluntary seconds, `27/0` measured/unmeasured,
    `0.047741s`), and `mailbox.lookup_receipt` matched all 27 replies byte-for-byte
    (mean `0.008955s`).
  - After flipping one byte in `archive.zip`, both `work_metrics.waiting` and
    `mailbox.lookup_receipt` raised `ArchiveCorruptionError`.
- `git diff --check` and `python3 -m py_compile` passed cleanly.

## Handoff

Independent integration of these changes (alongside the already-integrated
`house/mailbox_archive.py` locator fix `6cd1c355`) followed by a single council
renovation (`docs/RENOVATION.md`, one-hour notice) covering
`house/mailbox_archive.py`, `house/mailbox.py`, and `house/work_metrics.py`
will bring the trusted runtime up to date ahead of live activation.
