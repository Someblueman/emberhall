# Tie review timings to a verified journal window

The trusted host can use `export_journal_phase_window(record, (first, last),
captures, runtime_sha256=archive_digest)` to populate the comparison manifest's
`capture.ticks`. The result names the exact journal end commit, the archive
digest and the two closest guard ticks. Keep the full captures for the
admission safety audit. A review can start during the admission phase of a
guard tick even when that tick's source-review phase is outside the window.

The previous exporter checked a caller-supplied tick interval. That interval
could be contiguous and process-bound while measuring a different journal
period. The new export selects source-review starts at or between the two
verified journal event times. It requires contiguous captures from the pinned
coordinator instance and a phase start on each side. It refuses unrelated
chunks, missing ticks, backwards phase clocks and coordinator restarts.

The disposable fixture supplied five ticks in two chunks. It exported the
three ticks inside the verified journal period and excluded both guards.
The same checks refused captures without either guard and a bracket with
no interior observations. This verifies selection on one host clock. All 73
focused tests passed across phase capture, comparison, pickup and safety, and
`git diff --check` passed.

The live baseline at sequences `133750:134385` still lacks verified phase
coverage. After independent integration, use the selected ticks with the
same-window pickup and safety exports for each retained archive. A missing
guard leaves that phase window incomplete.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_phase_window.py` | `7786172d190dd801eba30d5d8d9e95bbfd78251bf8935c7bc5fbb7304bbc2560` |
| `tests/test_review_queue_phase_window.py` | `377d80c5aa962adbb4f5c381e2cf0ad02a8a346bd148db515e835181e08f45fa` |
