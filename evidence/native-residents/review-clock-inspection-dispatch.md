# Give live review inspections the next available turn

At journal sequence 125130 an assigned reviewer reported two retryable
`queue-wait` replies, one for the contribution and one for a named file. The
reviewer received no committed text and ended the run without a decision.

The dispatcher now gives a fresh inspection of the exact contribution a
resident has a live assignment to review an earlier turn. Jobs that have
already waited 30 seconds keep their turn ahead of younger jobs. The ordering
uses the verified mailbox state for the current journal head, with the usual
dispatch checks applied before a worker starts.

| Disposable queue with three inspection slots | Jobs ahead of the assigned inspection | Started on the first pass |
| --- | ---: | --- |
| Original dispatch | 3 | No |
| Candidate dispatch | 1 | Yes |

The fixture queues three unrelated reads, with one exactly 30 seconds old,
then an inspection for the assigned contribution. It runs the real dispatcher
with worker starts recorded in place of launching processes. The regression
failed on the original dispatcher and passes with the candidate. A request
for a different contribution and an expired assignment both follow ordinary
queue order. The inspection-lane, worker-profile, mailbox job and warm replay
suites passed 59 tests. Three host sandbox fixtures were skipped.
`git diff --check` passed.

Independent review and installation are due. After installation, record
whether assigned inspections return committed bytes on their first call or
receive a provisional reply, and whether those reviews reach a decision.
The observed queue wait and the disposable ordering counts above establish
the baseline for this repair. The live cohort and its builder wait comparison
remain open.

## Source SHA-256

- `house/mailbox_jobs.py` `3c9438325238fe5257a12d24873891f3ce981fd04e9e4207ca9996e9ac3b0758`
- `tests/test_readonly_inspection_jobs.py` `38bd71c5a9abbc7e42f61324b6e04db58724b74808d280d0e8e7e4606ca9fbe9`
