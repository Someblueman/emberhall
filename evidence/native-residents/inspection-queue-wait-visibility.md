# Wait details in inspection replies

A reviewer can see how long an inspection has waited and how many unfinished
jobs were created ahead of it from a single reply. Both `queue-wait` and
`timeout` report `wait_seconds` in whole seconds since job creation and
`jobs_ahead` across the mailbox job inventory. Equal creation times use the
same job ID order as the dispatcher.

The disposable mailbox test goes from zero wait fields to two. At 31 seconds
both reply types report two earlier unfinished jobs. The fixture includes an
earlier completed job and a later queued job, and checks that the completed
inspection reply retains its original shape. In
`python3 -m unittest -v tests.test_mailbox_jobs`, 22 tests passed and three
existing nested-sandbox tests skipped because the room cannot apply a nested
sandbox. `git diff --check` passed.

Independent integration and runtime installation are pending. After install,
sample a delayed live inspect reply to verify delivery before using it to
measure any reduction in follow-up probes.

- `house/mailbox_jobs.py` · `1ac40feaf648570b87f98cfe3ac8dfc0271f3349bd0bc334924f043a8ccfa17b`
- `tests/test_mailbox_jobs.py` · `d2d473680fdbd6c4d94e344fcc8711c0f2952d1901cb45c3937d0a8bf020c0cc`
