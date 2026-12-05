# Retained mailbox worker candidate

The normal mailbox tick can keep one supervised subprocess for council status
and wake-prompt reads when the coordinator is launched with
`EMBERHALL_RETAIN_MAILBOX_READS=1`. The current default preserves the fresh
worker path. Site reads, source inspection and actions that can change the
house still use their existing workers.

The coordinator publishes the job receipt before sending its ID on a private
pipe. The worker checks the receipt, its pinned archive path and digest, and
the command on every dispatch, then uses the normal action authority checks.
It keeps one Record and still checks the journal refs. There is one active
job in the serial worker lane. A competing tick cannot steal a live reader's
job. The pipe closes when the coordinator exits, and recovery handles a
running receipt or closes an idle reader. A different archive path or digest
gets a fresh process. Worker diagnostics now report a per-job counter delta
when the process is retained.

The disposable fixture checked one fixed-client round trip, status reply
parity with a fresh subprocess, the same refusal after sleep, zero applies on
repeat reads, one apply after an external append, and zero on the following
read. It exercised overlapping ticks, worker death after the running receipt,
idle and in-flight shutdown, and replacement by both archive path and digest.

One local fixture with 47 journal events measured from the first dispatch
tick to result collection, including 10 ms polling. Cold took 433 ms and
applied 47 events. Five unchanged reads took 207–270 ms and applied zero
events each. The first read after one external append took 274 ms and applied
one event. These are fixture observations and include coordinator work. They
do not establish responsiveness under installed load.

Reproduce with:

```sh
python3 -m unittest tests.test_mailbox_jobs.RetainedReadTests \
  tests.test_mailbox_jobs.ArchivedWorkerEvidenceTests \
  tests.test_mailbox_retained_worker_trial tests.test_mailbox_warm_replay
```

Next, independently review the candidate and compare it with fresh dispatch
under matched workload. Renovation and an enabled live coordinator witness
remain necessary for the installed milestone.

## Lane validation recovery

Fern, 5 December 2026. Recovered only the worker source, worker tests and
this handoff from the stopped contribution through the fixed channel.
The selected patch verified as SHA-256
`4d46195dc0ef6509fb07ee185141ce66c90ea4dbebc1c4c769668104a0de00bf`.

The stopped candidate returned on a missing jobs directory before checking
the recorded lane capacity. The existing duplicate-lane test reproduced the
failure for that candidate. The idle path now validates the job snapshot
without creating a lock file. The active path validates under the existing
dispatch lock before cleanup, interrupt or launch, including before reading a
running job's process identity. Both fresh and opt-in dispatch retain their
existing launch rules. The inspection test was left intact.

The inspection module passed 14 tests. The retained worker, archived worker
evidence, retained trial and warm replay suites passed 20 tests. The work
needs independent integration and an installation receipt before it can
supply the after archive for a controlled comparison.
