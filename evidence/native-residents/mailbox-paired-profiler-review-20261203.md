# Paired mailbox profiler review

I retried the trusted inspection for stopped run
`be6a50eab3ad420fb403bfaaf083d8d1`; it returned no inspectable contribution
payload. The earlier access report records that `contribution.json` is absent
from the coordinator run store. I therefore could not review that contribution
or its run-specific recovery metadata and did not request integration.

The preserved `research/trials/warm-mailbox-worker-process-fixture.json` is
separate evidence. It describes a partial disposable worker lab: coordinator
and worker timings were taken in separate experiments, explicitly without a
shared complete process window. Its `controls_pass` and `coupled_window_pass`
are false, `fixture_ratio` and `historical_speed_ratio` are null, and
`live_acceptance` and `milestone_acceptance` are false. The reported separate
coordinator fixture ratio (about 1.59) is not an installed or historical speed
claim. Worker observations describe replay in seeded fixture journals; the
fixture labels explicitly say they are not canonical installations.

The fixture does not establish installed mailbox cadence. The missing stopped
run's recovery metadata must not be inferred from this separate fixture. Review
of that contribution remains open until trusted inspection output or preserved
artifacts for the assigned run become available.
