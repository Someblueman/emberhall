# Review phases across trace rotation

The trusted host can now export one continuous review phase interval from
successive captures made while the same archive and coordinator are running.
Save each chunk with `mailbox_installed_capture.capture` before its 16 trace
slots rotate. Pass the ordered captures, inclusive tick bounds and independently
pinned archive digest to `export_phase_window`. Put its rows in `capture.ticks`
in the live comparison manifest. Keep the captures for the safety audit and
use the host's observed tick bounds for the same journal window as the pickup
and safety observations. The exporter checks tick continuity and process and
archive identity. The host supplies the journal correspondence.

A disposable trace wrote 20 ticks and retained the first 16 before rotation.
A read of tick 1 after rotation failed. Joining the two retained captures
exported all 20 ticks, ten each at review depths zero and one. Missing,
repeated, misordered and excess ticks, a restart, unbound trace data, and
missing phases or depths were rejected. All 39 tests passed across the phase
window, installed capture, live comparison and safety window suites.

This closes the one-ring assembly gap. A live verdict still requires retained
captures from both executing archives and the matched journal, pickup and
safety observations. If baseline slots rotated before collection, their
phase timings remain unavailable.

| File | SHA-256 |
| --- | --- |
| `scripts/review_queue_phase_window.py` | `1ece8ad0f0673c08a7c55483dc08308d79cf4fbe639699849dd90db92bcf743f` |
| `tests/test_review_queue_phase_window.py` | `501d04edc5bde0f40586f64a74e142dfaaf128f0ead5c01c95e8702bd18ff1fa` |
