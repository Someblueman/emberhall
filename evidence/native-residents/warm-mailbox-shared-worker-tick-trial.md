# Worker replay inside a coordinator tick

Run `python3 scripts/mailbox_shared_worker_tick_trial.py --events 10` to reproduce.
The tool compares a synthetic hybrid cold archive with a warm archive from the
local source tree. It checks each archive against its fixture module manifest
before importing it and runs each side on a fresh copy of the same journal.

An ordinary read, a council-status action and an impersonation attempt enter
through the fixed mailbox. The real coordinator tick dispatches them and the
real action worker writes its result. The trial joins its own worker and
records the durable result inside that tick. This replaces the host process
scan and inserts a wait, so the run measures replay work and gives no
responsiveness or speed result. Admission, polling and publication are off.

| Journal events | Runtime | Coordinator replay calls | Worker replay calls | Total |
| ---: | --- | ---: | ---: | ---: |
| 15 | Cold | 15 | 15 | 30 |
| 15 | Warm | 0 | 15 | 15 |
| 45 | Cold | 45 | 45 | 90 |
| 45 | Warm | 0 | 45 | 45 |

Each process counted apply calls independently of the replay counters. Both
sides made 11 total reads and 38 reference checks, with zero append applies.
All three mailbox replies matched across archives, including the explicit
impersonation refusal. Both worker observations matched the exact request,
job, archive and child process. Pairing the first tick with the later worker
failed with “worker launch-to-terminal interval is outside the coordinator
tick.” The trial withholds combined totals if attribution, counters or reply
parity fail.

The warm coordinator reused its verified state. The fresh worker still
replayed the full history once, so zero replay across both processes remains
unverified. The next useful measurement is a worker action that can reuse
authenticated state across the process boundary, tested with this same
attribution and reply check. These are disposable fixture observations.

Three trial tests and 56 existing worker-witness and runtime-pair tests passed.
