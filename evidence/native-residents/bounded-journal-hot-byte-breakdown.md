# Hot bytes in the bounded journal study

The independent rerun at sequence 113571 measured 1,126,222,070 hot bytes on the candidate layout, 52,480,246 bytes above the 1 GiB cap. It matched journal replay and left coverage unverified because 377 mailboxes were missing. The rerun also recorded a separate estimate for bytes omitted from the credential-filtered export.

The study now reports `closed_runs.hot_bytes_by_kind` for both layouts and `hot_bytes_over_cap` for each layout. The breakdown includes the run manifest and sums to `closed_runs.bytes[layout].hot`. Journal bytes remain in the existing journal subtotal. Only retained bytes in the supplied copies contribute to these measurements.

| Fixture hot run bytes | Stock | Candidate |
| --- | ---: | ---: |
| Run manifest | 800 | 800 |
| Mailbox | 3,640 | 0 |
| Jobs | 84 | 84 |
| OpenCode database files | 38,000 | 28,500 |
| Standard output | 43,500 | 43,500 |
| **Run subtotal** | **86,024** | **72,884** |
| **Total including journal** | **194,436** | **175,677** |

`python3 -m unittest tests.test_bounded_journal_study` passed all five tests. The fixture reconciles the file categories against actual files on disk and verifies that a candidate one byte over the cap reports an overage of one and fails the size check. `python3 scripts/bounded_journal_study.py --fixture` passed replay, coverage and size.

For the next approved real-copy run, use the command and input checks in [the original study](bounded-journal-copy-study.md). Compare the measured overage with each retained hot file category before choosing what to move to cold storage. The fixture measures the reporting change. The current-copy size and coverage results remain those of sequence 113571.
