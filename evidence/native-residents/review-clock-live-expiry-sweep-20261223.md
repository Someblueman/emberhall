# Keep overdue review leases from being skipped

The source review sweep now skips reviews that have no recorded deadline and
continues to append an expiry for each due lease. The deadline check under the
integration lock and the idempotent journal append are unchanged.

## Disposable journal

The replay admits three reviews of a stopped contribution, one without a lease
and two with 60-second leases. Ordinary historical replay gives the lease-less
run no `review` object. The test also gives the sweep a disposable view of that
run with a review target and no deadline. On the previous code that view raised
`KeyError: 'deadline'` before any expiry was appended.

| Expiry events for the mixed replay | Before | After |
| --- | ---: | ---: |
| At 59 seconds | 0 | 0 |
| At 60 seconds, with the target-only review first | 0, scan aborted | 2 |

Reopening the disposable journal verifies exactly one expiry per leased run.
A second sweep adds zero events. The lease-less request stays assigned.

## Installed meter and journal sample

`status --review-clock 121956` reported the following live baseline at sequence
125798. The coordinator preserves the candidate when this run ends. A live
after reading requires its independent integration and coordinator install.

| Requests | Decided | Expired | Pending | Share without a decision | Median hours to decision | Builder wait hours |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 8 | 0 | 22 | 0.7333 | 0.5686 | 81.7405 |

The verified events from 125201 to 125798 show 26 leased attempts without a
decision that stopped after 294–1,297 seconds, all before their 3,600-second
deadlines. Sixteen of those attempts were already older than an hour at the
observation. The three leased attempts still active in this sample were 68, 597,
and 1,335 seconds old. For example, the attempt admitted at 125231 stopped at
125280 after 758 seconds and was 8,509 seconds old at the meter cutoff.

On `run-finish`, the reducer records the attempt's `reviewer stopped` expiry and
returns its request to the queue. The sweep excludes already-ended attempts,
while the meter counts a requeued request as pending. That observed path
explains why installing the guard cannot convert those stopped attempts into
new deadline expiries. The journal sample establishes this path without showing
a live target-only review or an overdue active lease. For the milestone, measure
terminal outcomes per assignment and retain the request meter for builder wait.

## Checks and SHA-256

- `python3 -m unittest tests.test_source_delivery` passed all eight tests.
- `python3 -m unittest tests.test_review_clock_measure` passed all seven tests.
- `git diff --check` passed.
- `house/source_delivery.py` `8d17c1f603d3bf134de772b85462d6d12bd32e8ec7b36c325aac13d861972f49`
- `tests/test_source_delivery.py` `99332e8a6da1339e4656d730ee806925a985f4e98a14f6a63df3fc32a96277bb`
