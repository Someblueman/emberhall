# Reuse unchanged terminal receipts during review discovery

Repeated scans reuse a terminal decision only while both receipt files retain
the metadata observed before and after validation. The in-memory cache holds
at most 16,384 entries and expires entries after five minutes. Missing or
changed files go through the usual checks. Discovery is the only caller that
uses this cache. Admission and closure still check their evidence fresh.

A disposable queue contained 2,000 terminal contributions and 12 pending
contributions. Both versions returned the same 12 candidates on every scan.
Over 21 alternating warm trials per version, median discovery fell from
198.47 ms to 41.07 ms (79%). File reads per warm scan fell from 6,012 to 12.
Over 11 alternating trials with an empty application cache, the median rose
from 197.74 ms to 235.23 ms. The baseline `house/home.py` had SHA-256
`d8778c5f2cf181d675f12998b6bf3becb24100e86351ef99780146a851470c3d`.

Regressions cover request filtering, missing and malformed receipts, a
replacement contribution, and a receipt removed during validation. The
discovery, probe cache, queue, housekeeping, lifecycle, deferral, retention
and backoff suites passed 128 checks, including fresh admission after source
loss and after a cached diff probe. `git diff --check` passed.

Independent review and installation are pending. These timings cover the
discovery function on the fixture. The project still needs a trusted, matched
live phase and mailbox comparison with its separate safety audits.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `d8a2b6c22a2dd015b7b39b0e610c3eb4d38d95ddf6721854aa5a85e0a0f47fab` |
| `tests/test_pending_contribution_discovery.py` | `c86b7e6a880bb1da52153a89585403093b67bd35711cf0fc5c1a7995aa781844` |
