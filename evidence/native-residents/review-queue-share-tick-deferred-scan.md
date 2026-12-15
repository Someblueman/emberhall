# Share one deferred review scan across the coordinator tick

The review queue and admission now use the same tick-local deferred-decision
cache. With a stable queue they share one scan. Admission reads the journal
again after servicing the mailbox, so a new request, a changed receipt or a
crossed deadline can trigger a fresh decision. The cache keeps only the
latest fingerprint and stores a scan against the inputs observed before it
started. A receipt written during that scan therefore triggers another scan
on the next lookup. Admission still checks the selected contribution fresh.

A disposable comparison ran the two deferral lookups against 4,000 completed
runs with a fixed unreadable-evidence response. Both versions returned the
same decisions. The baseline coordinator source had SHA-256
`826a6fb543fa1586368da6902d5c8b61d2ced24cf36af2fedbc70f7c1dd7801c`.
Each arm ran 51 times in alternating order. Times are medians for the two
lookups combined.

| Pending reviews | Scans before → after | Time before → after |
| ---: | ---: | ---: |
| 1 | 2 → 1 | 0.642 → 0.505 ms |
| 20 | 2 → 1 | 1.549 → 1.285 ms |
| 80 | 2 → 1 | 4.854 → 3.972 ms |

The coordinator regression covers both phases with a stable queue and a
request arriving between phases. A separate regression writes an integration
receipt during the deferred scan and checks the next lookup. The existing
fresh admission test loses the selected contribution's source before the
start and observes that the review stays pending. All 198 checks passed
across deferred caching, help backoff, source prerequisites, probe caching,
coordinator tracing, review throughput, housekeeping and review lifecycle.
`git diff --check` passed.

Independent integration and installation remain due. The fixture measures
deferral lookups. The project's trusted 20-run comparison still needs live
phase, pickup and safety evidence. Contribution discovery still scans rooms.

| Source file | SHA-256 |
| --- | --- |
| `house/home.py` | `d8778c5f2cf181d675f12998b6bf3becb24100e86351ef99780146a851470c3d` |
| `house/source_delivery.py` | `e3bd1b38eb3b5bfe6731ec494733b7585ff95184d103a9ecdffb90c8d9a40407` |
| `tests/test_home_deferred_cache.py` | `6fb12ae71a5382666adc58ff0c983ac5ead8c08ad30b660791ce38dc1a972b81` |
