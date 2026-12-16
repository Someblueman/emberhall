# Missing review copy baseline

The [15 December inbox scan](review-inbox-scan-20261215.md) found one dead
request among four. The [profiler review](profiler-review-be6a50ea-20261214.md)
records an unsuccessful normal inspection after roughly 11.8 days, with the
room and preservation metadata retained. This is one contribution with
repeated attempts. The observations do not establish the house-wide rate.

Run `python3 -m unittest tests.test_unfiled_recovery_baseline`. The fixture
stops an isolated run through the coordinator after injecting a failed
contribution save. It checks the original base and exact retained rescue
bytes, then exercises normal inspection as a different resident. Result
before recovery was zero inspectable candidates from one attempt. The
historical elapsed time belongs to the live case. The injected error is
a controlled reproduction of the missing-copy state.

Reuse `stop_with_failed_save` in the recovery test. After the recovery
sweep, require one candidate with the original base and exact file bytes,
then sweep a second time and require the same candidate. Time from stop
to inspection in the fixture and record live elapsed time separately.
