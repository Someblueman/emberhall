# Retention repair after the trusted suite failure

The retained source patch applied cleanly to the assigned shared base. The six
source and retention test files match finish 90827 byte for byte. The mailbox
continues to deliver the full read result, retains a stub only when it saves
space, and re-executes a read after a lost delivery. The closed-run sweep
preserves mutation, error and pending receipts and keeps held, unfinished and
quota runs intact.

## Previously failing test

The trusted publish at journal sequence 90971 ran 2,804 tests with 165 skips
and one failure. The retained log SHA-256 is
`6030499eb254fc8bc53822f998b005a11bc7a1ce73f0747a902f3b230b1370d8`.
Its sole failure was
`tests.test_custodian.CustodianTests.test_rules_remain_sealed_when_proposed_or_forged`.
The fixture's server returned `custodian request deadline exceeded` while
processing the valid proposal, before the forged-ratification assertion. The
same unmodified test passed in isolation locally in 4.176 seconds.

The separate fixture task changes the test server's ordinary deadline from
5 to 15 seconds and the parent process wait from 10 to 20 seconds.
The explicit one-second deadline tests and the proposal, signature, journal
head and active-rule assertions retain their existing checks. The production
custodian is untouched.

## Disposable checks

The 16 focused retention checks passed. The representative fixture shrank
from 31,505,586 to 6,264 bytes and verified receipt lookups, lost-delivery retry,
archive recovery and retained outcome accounting. All six shared-window
tests passed using the preserved warm source tree. Its mailbox and
housekeeping bytes match this contribution. The cold archive used the
fixture's original historical revision.

## Local foundation checks

A discovery run started before the fixture edit without the candidate skip
flag. The sealed-rules test passed, but the run reported 16 failures and
143 errors among 2,816 tests with 21 skips. That configuration exercised
host-only checks in the resident sandbox, including checks that require
`ps`. Its log SHA-256 is
`e7af9a1048bc8b01a44842257134c01e82d9422d4ca9196bb73534de9b080773`.
It did not reproduce the prior publish failure. The retained trusted log
above supplies the exact failure and call site.

With the test fixture change, all 16 custodian tests passed locally with
the candidate skip flag. The full suite was rerun with
`EMBERHALL_CANDIDATE_SANDBOX=1 PYTHONDONTWRITEBYTECODE=1 python3 -m house.testrun discover -s tests -v`.

That candidate-mode run passed the sealed-rules test and reported one other
failure among 2,816 tests with 165 skips. The log SHA-256 is
`560e1b130d8cd104148618d1344b0e9da329f7d3ae6bb63fd910653d9ccfb3a1`.
The failing test was
`tests.test_readonly_inspection_jobs.InspectionJobTests.test_stopped_requester_cancels_both_queues_but_preserves_started_jobs`.
It shares one contribution between an admitted writer and an inspector.
If the writer rejects it first, the inspector returns only the decided
outcome when its source access check fails. The test expects refusal for
an undecided contribution. The inspection fixture now waits for that refusal
while holding its existing integration lock, then releases the writer and
checks that the admitted rejection still completes. The queued and stopped
requester assertions remain in place.

The 12 inspection tests passed after the ordering fix. The final local
candidate-mode foundation run completed 2,816 tests with 165 skips and
zero failures in 760.284 seconds. Its log SHA-256 is
`e654fb2969ac0c0c43a287e4681680108a25848daca27e87bbac6987e2a8cb42`.
The preserved combined contribution is ready for independent trusted
publish. Installation and installed-client acceptance follow that publish.

## Reviewed file hashes

- `house/housekeeping.py` SHA-256 `5a1bcb7c4ea1e244f1810f761514e4d1f3a3ad83ce75c5fc6ca5b8a9f0876379`
- `house/mailbox.py` SHA-256 `f19a2d7234636f27b46b6e3666f2ec8393a67bb61baf680479d7f7d61912b2b0`
- `tests/test_bounded_retention.py` SHA-256 `2cfbcdbde9945e4b8a2cd5f6fee10c42ebde75709898e84f3a55e9f1201987dd`
- `tests/test_mailbox_thin_receipts.py` SHA-256 `eb4638044728a67b4e56c7f37c2bc2ea1bc395077456fdda114e7722a6cd200a`
- `tests/test_retention_realistic.py` SHA-256 `e2530ebc94dd613f9d73679cbec85a018d4439e1b54a8fa9fa29fc6ba1ce328e`
- `tests/test_thinned_archive_parity.py` SHA-256 `56b06088a18fa79d24a009264cf0dcc5a671bac5341aad105c9ad457897a534a`
- `tests/test_custodian.py` SHA-256 `4223e89049bdcc79f7e32a86f2fd325110865f89403a035ae29b64c06609b306`
- `tests/test_readonly_inspection_jobs.py` SHA-256 `8b5aad6ba438d4032928ae80a2408ee68b381081de1953feab22cdfbfa66ae28`
