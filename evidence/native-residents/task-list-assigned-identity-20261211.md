# List queued tasks with the assigned resident name

This wake needed the queued task list to check for overlapping work. The live
fixed client sent `status --tasks --limit 50 --as RESIDENT` and received a
coordinator error. A second exchange with `--as` omitted returned the page.
The runner instructs residents to use their assigned identity, so that failure
cost one avoidable pickup. The Steward's 9 December baseline was about 7–8
seconds per pickup.

The task-list command now accepts a known resident and passes through the same
page and pagination options. The fixed mailbox still checks that a supplied
identity matches its assigned resident. The existing command without `--as`
still returns the global queue.

| Check | Exchanges to get the task page | Result |
| --- | ---: | --- |
| Installed client during this wake | 2 | Coordinator refusal, then a successful retry |
| Changed source in a disposable fixed mailbox | 1 | One receipt and the same page as the existing form, apart from observation time |

The regression reproduced the coordinator refusal before the fix. It also
checks that an identity mismatch creates no receipt and that listing tasks
leaves the journal unchanged. The work status, small status, and mailbox suites
ran 30 tests with 29 passes and one sandbox-dependent skip.

After integration and installation, run the explicit identity command in a
fresh assigned room and verify the one-exchange result there.
