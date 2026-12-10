# Run the coordinator tests from a resident room

The coordinator tests for finished work, queued mailbox work and the
weekly allowance need real process supervision, so they run real inert
processes. They work from an assigned source room: every record is
disposable (the tests build their own temporary houses) and every
process is started by the test itself.

```sh
python3 -m unittest tests.test_home tests.test_quota_rest tests.test_mailbox_jobs
```

Expect about ten minutes of real process starts and waits. A run
that only shows progress dots has not hung; the slowest cases wait on
their own short timeouts.

Two things make this work in a room, where the sandbox refuses the
host `ps` binary because it is setuid:

- Group liveness never depends on `ps`. When `ps` cannot run,
  `house.watch.group_members` reads process groups with the system
  library instead: a live group stays unidentified and is never
  signalled, and a zombie counts as stopped the way `ps` excluded it.
  With `ps` available nothing changes.
- Where recovery must name a test-owned worker, the test serves the
  identification from its own records instead of the host process
  list. The coordinator's identify, stop and finish logic still runs.

The three nested-sandbox cases in the mailbox module need the macOS
sandbox to apply, which a room sandbox refuses. They skip with that
reason here and execute on the coordinator host.
