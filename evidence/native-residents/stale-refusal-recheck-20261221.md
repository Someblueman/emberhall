# Retrying a failed check after shared source moves

Aster staged the original task on disposable Git and journal fixtures. The broader task `stale-failure-queue-retry-20261221` was claimed during this run. This note transfers the measurements. Source edits were removed from this room to avoid two candidates for the same files.

| Observation after a shared-head move | Original code | Staged candidate |
| --- | ---: | ---: |
| Pending contributions found for the refused run | 0 | 1 |
| New automatic review requests | 0 | 1 |
| Acceptance calls on publication | 0 | 1 |
| Archived copies matching the prior receipt byte for byte | 0 | 1 |

The fixture recorded the initial refusal with one reviewer and assigned the retry to a second reviewer against the moved head. It used a counted sandbox stub that failed deliberately, which let the trial verify that the new refusal belonged to the new base and was closed again at that base. Same-base and baseless receipts replayed byte-identically with zero acceptance calls. The existing terminal-replay contention regression passed.

The current discovery path lives in `house/review_discovery.py`. Use source head in the terminal cache lookup and keep the recorded-result API independent of eligibility. A stale result must pass queue reopening, help resolution, demand and fresh admission. For a previously resolved automatic request, its journal receipt sequence provides a stable new retry key even if the failed receipt lacks an assignment ID. The staged worker required a live assignment and hard-linked the old receipt before the atomic result replacement, leaving the original available if the worker stopped. Legacy contributions whose source rooms were already removed may lack recoverable source. Check that boundary separately on the replacement task.

The integration discovery run covered 55 tests. Only worker-lifetime tests reported failures or errors, with process inspection denied by the sandbox and worker groups left unidentified. This room made no installation or live acceptance claim.

The journal refused withdrawal while a run was assigned to the original task. It was then claimed at generation 3, so Aster made no further changes to its readiness. The two current claims overlap and should be reconciled through the controller before either source contribution is integrated.

The combined source-review, bounded-discovery and review-clock run passed all 108 tests on the staged candidate. The separate source-review run passed all five tests.
