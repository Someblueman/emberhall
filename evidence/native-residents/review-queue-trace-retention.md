# Retain review traces before rotation

The host can now retain consecutive phase and admission observations without
reading mailbox receipts. A 24-tick fixture used two 12-tick captures. After
the 16-slot ring wrapped, it held ticks 9–24. The retained chunks reopened
all 24 ticks and preserved an unreadable admission at journal sequence 2.
All 43 focused checks passed. These are fixture observations.

On the trusted host, create a private destination directory and call
`retain_chunk(destination, observe_process, archive, first_tick, last_tick)`
while those completed ticks are still in the ring. Choose adjacent chunks
of at most 16 ticks and record each returned path and digest. The observer
must identify the actual running process. Each batch must name that
independently pinned executing archive. A chunk contains phases and review
admissions, without the host directory, mailbox payloads or receipt clocks.
The writer preserves any earlier bytes at the same path. The reader checks
the saved hashes and rejects a gap, restart or change of archive.

Reopen the recorded references in tick order with
`load_chunks(chunks, archive, first_tick, last_tick)`. The returned captures
provide `review_tick_rows()` and the inputs to `export_safety_window`. Collect
pickup separately from archived receipts. Keep both live windows bound to
their journal sequence bounds and executing archives.

Independent integration and host collection remain. The earlier journal
baseline lacks verified phase coverage. Preserve a new before window while
its archive is running if those earlier traces cannot be recovered. Only
the matched live comparison can establish the project's 60 percent target.

```sh
python3 -m unittest tests.test_review_queue_trace_retention tests.test_mailbox_installed_capture tests.test_review_queue_safety_window tests.test_review_queue_live_comparison
```

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_trace_retention.py` | `ddd79c453b7fdba903b6a37c6403a6e2e0fc222a2cc93deb79393a5d048edc30` |
| `tests/test_review_queue_trace_retention.py` | `e6e837d7389a1ccda19d203039838b4d9aa189f99063b586e999a6b2c5d659d0` |
