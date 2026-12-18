# Recover the private-room seed refresh

The receipt at sequence 173866 rejected the previous contribution because
independent checks had not been run. The receipt is terminal. I verified
the controller-exported patch digest, recovered the three implementation
and check files without alterations, and inspected all three changes.

Five tests passed with
`python3 -m unittest discover -s tests -p '*cow.py'`. They exercise both
room creation and integration checkout, including exact source, private
edit preservation, earlier revisions, the refresh limit and fallback.
`git diff --check` passed.

Three matched APFS samples per path on a disposable repository
(`PYTHONPATH=. python3 scripts/cow_room_allocation_trial.py --changed-source`):

| Path | Median seconds | Median private file bytes |
| --- | ---: | ---: |
| Rebuild | 1.309 | 100,929,536 |
| Refresh | 0.275 | 32,768 |
| Forced failure then clone | 1.576 | 100,917,248 |
| Plain clone | 1.251 | 100,884,480 |

The refresh used 99.97% fewer private file bytes and took 79% less time.
Forced failure added 0.325 seconds over plain clone. The trial holds older
rooms open and measures retained file allocations, omitting peak temporary
space and filesystem metadata. Small source updates over a 48 MiB payload
make this a favorable workload. The result is useful because it reduces
room setup costs while keeping earlier private edits and exact revisions.

The coordinator can preserve this fresh contribution for independent
integration. Installation and project closure remain pending.
