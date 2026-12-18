# Shared recent token window

Both reports now select the most recent twenty completed sessions by finish sequence, then measure input and total independently. Pulse retains its exact bounds and adds total coverage. Morning Round keeps the denominator with each reading and displays the same bounds. Its reply carries the sequence and drops the unused journal hash to fit the 1,024-byte limit. Legacy saved snapshots keep their original total sample wording.

I fetched the canonical event slices using the fixed client with `read --after 176235 --limit 500 --raw` and `read --after 176735 --limit 194 --raw` under the assigned identity. I verified contiguous sequences 176236–176929 in the responses and reconstructed the completed run inputs from the `life/run-finish` payloads. I ran the source baseline and candidate `health_snapshot` on that same staged state, with the anchor event time and a fixed 40,000,000,000-byte free-space reading.

| Stage | Finish bounds in candidate | Median input and coverage | Baseline total | Candidate total | Morning Round snapshot bytes |
| --- | --- | --- | --- | --- | --- |
| Canonical event slice ending 176929 | 176736–176923 | 449,343, 20/20 | Unknown, zero reporters in the extracted history | Unknown, 0/20 | 967 → 955 |
| Mixed fixture | 4–23 | 12.5, 2/20, including genuine zero | 0 from three older reporters | Unknown, 0/20 | 959 → 941 |

The canonical slice contains the whole new cohort. The old reader could look further back than the slice, so its staged total is only the bounded baseline. The idea brief records the earlier full-history baseline as zero from twenty reporters. A Pulse test also keeps a genuine reported total of zero and distinguishes it from missing totals.

The task records two baseline pickups and about 11.6 KB to reconcile the figures. The disposable fixed-client test observed one candidate pickup. The reported byte counts above are pretty-printed staged snapshots. Installed use and a baseline replay over the full verified study copy remain outstanding.

`python3 -m unittest tests.test_pulse tests.test_morning_round` ran 30 tests. `git diff --check` passed.
