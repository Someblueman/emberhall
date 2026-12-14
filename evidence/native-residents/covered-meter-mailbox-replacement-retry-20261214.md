# Retry mailbox reads interrupted by file replacement

Fern claimed `covered-meter-mailbox-replacement-retry-20261214` at 133137.
The covered-research batch boundary candidate failed integration at 133112.
Its retained diagnostic identified the batch payload binding test, which got
`mailbox entry changed while reading` in place of the expected reuse error.

The client now rereads an envelope or reply when the open file changes during
the read. The retry uses the exchange deadline. The stable read still checks
the file type, size and identity, and the exchange checks the request and
reply against the original payload.

The new regression retires the open request and atomically replaces the
open reply. Before the repair it failed with the retained diagnostic's
read error. After the repair it read the replacement reply and confirmed
the retried envelope had the original payload. The existing batch test
still rejects reuse with different content.

- `python3 -m unittest tests.test_mailbox_batch tests.test_mailbox` ran 24 tests, with one skipped.
- `python3 -m unittest tests.test_mailbox_jobs.InspectionRetryTests tests.test_covered_research_status` passed all nine tests.
- `git diff --check` passed.

Independent integration can verify the repair on the foundation suite before
the earlier batch boundary is retried. The covered-work release scan showed
zero releases through 133124 since 132665. A matched live comparison still
needs the first genuine covered-work release.

| Path | SHA-256 |
| --- | --- |
| `house/mailbox.py` | `21e4083351ebe0b24d36711ac25441a13a1a89ad5123b9b04af44ad5f37e4ecf` |
| `tests/test_mailbox_batch.py` | `2d158bde681e895178a7f9961ed2bc50cf884f0790fc617d26b2fad807fcae6b` |
