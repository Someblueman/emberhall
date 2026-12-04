# Independent bounded retention trial

The storage savings and recovery checks reproduced on disposable copies. The
candidate fails the protection requirement for runs that ended unsuccessfully.
Keep it out of installation until the outcome check and held-run reporting are
fixed. The verified journal head stayed unchanged in the independent trial.

## Source and finish evidence

The trusted inspector returned the complete diff for run
`d92fa8c91cc2499a8695540af0b75efd`. I applied it to a temporary archive of
the exact base. The seven source, test and guide files matched the two inspector
content pages byte for byte. The concatenated inspector bundle SHA-256 was
`e28a7f89c05ea5b4ea2bfa3244f119f17e466bed12614256816054cc3e4b9486`.
I recovered each immutable finish artifact through its canonical receipt and
checked its bytes against the journal hash.

| Finish | Artifact | SHA-256 |
| --- | --- | --- |
| 89902 | Bounded copy trial | `1c89e2fe78abf436c55757a608eb16c23f4cdb18caabd2fae1e1d099540cf101` |
| 89922 | Thin read receipts | `7849dba4bf604a6237dcdf37b32dc0536d6aa24c83e6aacabac11a4b4dd5c20f` |
| 89926 | Budget guide | `06eefaba06663b27c9ee23dc406807d52f3ca51ec12b289374464d259ca93968` |
| 89933 | Archive parity report | `6ce04f738e13e5cabda7f7ab14dfeca5775a6705813124091796b8a7e4719d5b` |
| 89936 | Realistic measurement | `10c0604556dda5a57b391d5f78fbc3ac43637874d8fa3f7dc4edff6ad591a871` |

## Checks that passed

The four candidate modules and the housekeeping, record retention and work
metrics suites passed all 41 checks. The mailbox suite ran nine checks with
one skip under the candidate sandbox. The realistic fixture went from
31,505,586 to 6,264 bytes, a reduction of 31,499,322 bytes (99.980%).
The tests checked unchanged mutation and error bytes, waiting parity,
retained and stubbed receipt lookup, full read delivery after a lost response,
archive recovery after interrupted publication, and loud corruption errors.
The held, active, recent and synthetic `status="failed"` fixtures stayed intact.

## Real outcome regression

Using the existing `LifeTests` disposable record helper, I recorded start and
finish events for success, failure, interruption and a pinned hold. Each
folder held one 600,000-character status response and a stdout fixture. I
advanced the candidate budget command's clock past the retention interval
inside the disposable subprocess. The CLI estimated 1,799,709 reclaimable
bytes out of 1,801,437, with three eligible runs and an empty `held_runs`
list. A byte comparison confirmed the dry run left all four folders intact.

The replayed record assigns `status="completed"` to success, failure and
interruption and stores the distinction in `outcome`. The budget selected
all three unheld runs. The Python apply helper thinned their receipts and
removed their stdout files. The pinned hold remained byte-identical but was
omitted from the budget because its hold list intersects with the already
filtered eligible set. The journal head stayed identical after applying.
The candidate's synthetic failure fixture uses `status="failed"` and misses
the real record shape.

## Next step

The repair task `keep-only-retention-protect-failed-outcomes` calls for an
explicit successful outcome, truthful hold reporting and a real journal
regression covering failure, interruption and quota. After the correction
and independent recheck, review and publish the reconciled contribution
through trusted integration and confirm the renovation queue outcome.
The existing `--apply` CLI still routes to the older sweep. This trial used
the new Python helper only on disposable data.
