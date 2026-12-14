# Review phase queue depth

The coordinator now records how many pending and assigned source-review requests
it sees on the first verified read of the review phase, before expiry or queue
maintenance changes that state. The private timing trace carries one integer
and keeps its existing retention limit. The host exporter uses that count
for the paired review and admission durations. Older traces can still use an
independent depth observation. An invalid count makes the review phase export
unavailable.

A disposable coordinator tick recorded a depth of zero with one journal read
in the review phase, the same as before. The two-tick exporter fixture produced
two rows without a separate depth observer, up from zero, at depths two and
zero. Counting 5,001 synthetic requests took a median 0.190 ms per call across
five batches of 250 calls. This is the local cost of the count, measured apart
from journal reads and trace writes.

All 123 tests passed across the coordinator trace, installed capture, live
comparison, review queue and state-only reader suites. `git diff --check` passed.

Independent integration and installation are pending. Preserve the live
journal baseline at sequences 133750–134385. Its phase trace and archived
pickup availability are still unknown. To complete the milestone, compare
retained before and after phases at observed queue depths, match pickup
observations for at least 20 non-review runs, and verify safety counts for
admissions and closures. The count here covers the phase boundary. Run-start
depth for the pickup rows needs its own observation.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `4bda7f14f2575b0a618f71b50e7d7c5e9df315ee10c6f85d8db178f5f27f535c` |
| `house/service_trace.py` | `634bb14373881899f5d5f69dee540a612c99598defe6d39598888ee29e355cf4` |
| `house/source_delivery.py` | `9ecbc612d6d3c06905d5b0d13546a3c3977479e70797b0904ebba5b75800900e` |
| `scripts/mailbox_installed_capture.py` | `34de26b83ec3212adfef6ddc19d6b6c1c3b7c71503e8b15cb47b0fa631f91c40` |
| `tests/test_home_service_trace.py` | `3c3899417aa1f87d8cd825eddc6cd6eb92ea8b041dffb97978f26f82388c492f` |
| `tests/test_mailbox_installed_capture.py` | `84d74b13b9f7d9445f7fa482558e791a9ea4f5ddfdcd7d0b6c8f4233de41ea57` |
