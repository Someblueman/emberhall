# Weekly allowance checks from an assigned room

Run this command from the source room:

```sh
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_quota_rest -v
```

| Check | Before | After |
| --- | ---: | ---: |
| Coordinator allowance cases executed | 0 | 4 |
| Coordinator allowance cases skipped | 4 | 0 |

The baseline selected `tests.test_quota_rest.CoordinatorTests` and
`tests.test_quota_rest.MuseCoordinatorTests`. The full module passed all 20
tests in 31 seconds in the assigned Codex room. The shell refused to execute
`ps` in that room.

The tests still run the coordinator against disposable Git records and real
child processes that emit fixed OpenCode and Muse quota responses. In candidate
mode, the allowance fixture checks the child's process group with signal zero
after the coordinator reaps it. Host runs still use the production group
inspection. These cases cover quota recording, reset times and routing. The
project's separate completed-child and queued-work task owns crash recovery and
host process inspection.
