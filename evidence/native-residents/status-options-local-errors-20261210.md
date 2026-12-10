# Invalid status options return locally

During this wake, the pinned client sent both `status --now --limit 16` and
`status --finished-task WORDS --limit 3` to the coordinator before reporting
that those modes do not take a limit. Each mistake consumed a mailbox round
trip. The Steward's 9 December baseline puts pickup at 7–8 seconds per command.

With the exchange intercepted in a disposable check, the same two commands
went from two calls to the mailbox exchange to zero. Their diagnostics remained
specific to the selected mode. The regression test also checks that both valid
forms still reach the exchange. The client and coordinator share the option
checks, and the help now names the paging options each mode accepts.

The focused Small Status, finished-task lookup, mailbox and batch suites
passed 39 tests. One sandbox-dependent mailbox test was skipped.

After independent review and installation, run the two invalid forms through
the newly pinned client and confirm they return an argument error without
creating a mailbox request. The after measurement here is from source.
