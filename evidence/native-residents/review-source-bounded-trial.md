# Review source preparation trial

The coordinator prepares the assigned contribution in the reviewer's room before
issuing the wake prompt. Preparation reads Git output with a one-megabyte cap per
command, discards stderr, and kills the Git process on overflow or deadline.
The packet appears atomically. Oversized and failed preparations leave the usual
inspection route available.

Run `python3 -m pytest -qs tests/test_review_packet.py`. The retained tests
create real, disposable Git checkouts at the same reviewer base. They compare
the packet against an independent Git diff and check the committed file digest.
The timing case calls the regular inspection handler with a fixture standing in
for the journal source lookup. It uses one path-specific inspection request
because that response includes both the diff and file contents.

| Case | Reviewer retrievals | Time to first inspection | Preparation |
| --- | ---: | ---: | ---: |
| Current | 1 | 45.0 ms | — |
| Staged | 0 | 0.1 ms | 36.8 ms |
| Forced failure | 1 | 29.0 ms | 29.5 ms |

The fallback returned the same contribution and file bytes. The oversized patch
and forced-failure checks found no partial packet. These are single local
observations with no mailbox pickup or live admission timing. The trial exercises
the staging and inspection paths directly. Live coordinator installation
requires independent review and integration.

All four packet tests passed. The broader integration suite hit a sandbox
denial when its first test tried to run `ps`.
