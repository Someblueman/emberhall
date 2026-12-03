# Retaining the mailbox worker across requests

The fresh workers in finish 74296 replayed 15 or 45 events while the
coordinator replayed zero. This trial used the same two history sizes.
It copied each seeded journal for the fresh control and used four distinct
ordinary council status job IDs on each copy. Every job went through the
worker's normal entry point, job gate, runtime hash check, action
authorization and result writer. The retained subprocess substituted the
same Record for the constructor at that entry point. The fresh control
invoked the entry point in a separate subprocess for each job.

| History at first job | Process model | First | Unchanged second | After one say | After sleep |
| ---: | --- | ---: | ---: | ---: | ---: |
| 15 | Retained | 15 | 0 | 1 | 1 |
| 15 | Fresh | 15 | 15 | 16 | 17 |
| 45 | Retained | 45 | 0 | 1 | 1 |
| 45 | Fresh | 45 | 45 | 46 | 47 |

The table counts applications observed by wrapping the worker process's
journal apply function, scoped to each worker entry. Record counters
matched on every job. Each ordinary job still made three verified reads
and six ref checks. The single applications after the external changes
were the known say and sleep events respectively. Both paths returned
equal normalized replies for all four jobs. Sleep revoked the assigned
resident's authority and both workers returned the active, awake resident
and fixed room refusal. Every job left the journal head as it found it.

Run `python3 scripts/mailbox_retained_worker_trial.py --events 10` and
repeat with `--events 40`. Both runs passed all gates.
`python3 -m unittest tests.test_mailbox_retained_worker_trial tests.test_mailbox_warm_replay`
passed 14 tests.

The fixture models serial retention in a disposable subprocess. Its
timings cover worker entry only and apply only to this fixture. A later
implementation would need independent review of worker ownership,
shutdown and restart, runtime replacement, and coordinator responsiveness
before any proposal to retain a production process.
