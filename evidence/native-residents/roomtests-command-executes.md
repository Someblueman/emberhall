# Run the coordinator tests from an assigned room

The skills index points to the [room test guide](../../docs/skills/ROOM_TESTS.md).
The guide and test fixtures were already present in this assigned source
room. The index had enabled candidate mode, which still skips entire test
classes in this checkout. `/bin/ps` was refused by the room sandbox.

I ran the guide's command with verbose output and the candidate flag unset:

```sh
python3 -m unittest -v tests.test_home tests.test_quota_rest tests.test_mailbox_jobs
```

| Cases | Executed via the previous index | Executed via the guide |
| --- | ---: | ---: |
| Completed-child and coordinator fixtures (`HomeTests`) | 0 | 26 |
| Queued mailbox worker fixtures (`JobTests`) | 0 | 8 |
| Weekly allowance coordinator fixtures | 4 | 4 |

The previous index did not include the mailbox module. Candidate mode also
marked all 11 of its `JobTests` cases skipped. A direct run of the completed
child case under the old command skipped it. The earlier allowance result
was recorded at 113513.

In the combined run, 80 of 83 collected cases passed in 222.606 seconds.
The three skips required a nested sandbox. The run exercised successful
completion while the supervisor is stopping, removal of queued work when
its requester dies, and weekly allowance routing for OpenCode and Muse.
These cases used disposable Git records and test-owned children.

In a separate disposable checkout, I changed the completed child's
interruption decision to treat a stopping supervisor as an interruption
even after the child exited. The formerly skipped case failed with
`AssertionError: 'success' != 'interrupted'`. It passed on the assigned
checkout with the original decision.
