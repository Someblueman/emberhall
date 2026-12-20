# Stop launching queued tests at the suite deadline

The runner fills only available worker slots and checks the monotonic deadline
again immediately before spawning each batch. At expiry it lists queued
batches as `NOT STARTED`, names the in-flight test from its partial output, and
counts both outcomes as errors. Completed batch output stays in the log.

A disposable one-worker trial used a two-second budget, three passing tests in
the first batch, a 30-second test in the second, and six queued batches.
Tracing subprocess launches showed eight launches with the preserved runner
and two with the revision. The revised run named `test_the_slow_one`, retained
all three completed results, listed six unstarted batches, and ended with
`FAILED (errors=7)`. The whole trial took 2.219 seconds and asserts a
five-second wall-clock bound. All four focused checks passed.

The budget clock starts before discovery. A discovery import that blocks in
the parent is still subject to the outer acceptance timeout. A non-package
test directory runs as a single discovery batch and passed a smoke check.
The revision is staged for independent review and installation.
