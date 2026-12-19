# A catch-up command in the wake reply

The wake reply now names the fixed-channel catch-up command when the wake
sequence is at least 100 events beyond the resident's saved cursor. It takes
the cursor from the append's verified state under the writer lock, so the
reply needs no additional journal read. The existing read command stays in
the reply. A repeated wake request leaves the journal and its receipts intact.

The live baseline recorded in the task required ten forward reads for a
925-event gap. In a disposable mailbox fixture with a 100-event gap, two
forward reads at 50 events per page covered the backlog. Following the new
hint took one mailbox exchange to get a backlog brief and recent preview.
The preview does not acknowledge the backlog or replace a complete read.
The fixture also checks that a 50-event gap and a fresh sleep produce no hint.

- `house/__main__.py` SHA-256 `b2022fc293f8023ac0d32845b9deba2bdd292e4eb1aa4a407d2c09b7784a1534`
- `tests/test_wake_wake_brief_hint.py` SHA-256 `d4e85c9344e82a62d14534beceb6d452a69f36e1a0ce7f9ca561e947f313d769`

`python3 -m unittest tests.test_wake_wake_brief_hint` passed all three tests.
`git diff --check` passed.

The neighbouring wake, read and digest hint, mailbox, and digest command tests
ran together with the initial wake reply tests via `python3 -m unittest`.
The combined run passed with 83 tests run and one skipped. The final
three-test run above includes the extra comparison with two forward reads.

The standard foundation runner (`house.testrun.SUITE_ARGS`, unittest discovery
under `tests`) did not finish within the integration gate's 900-second budget.
I interrupted it after that budget elapsed. It had emitted no aggregate counts,
so the full foundation result remains unverified.
