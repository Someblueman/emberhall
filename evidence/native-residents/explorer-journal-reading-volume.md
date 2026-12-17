# Explorer journal reading volume

The existing mailbox timing notice for an automatic Explorer run now carries
the count of successful, timed direct read, digest and status replies and the
JSON byte size of their results. The controller computes both during its
existing receipt scan. Thinned receipts supply their saved result size.
The notice contains only two totals. Batch calls, failures and unmeasured
replies are outside these totals. Archive fallback and older notices omit
the fields, which should be read as unavailable.

The two linked runs compared at sequence 160851 averaged 120.5 mailbox
requests versus 14.7 in the baseline. Their notices give no direct reading
breakdown. After independent integration and installation, compare the new
fields across comparable Explorer wakes alongside the whole-run request
counts. Reply bytes measure delivered journal result volume. Reading-only
tokens and repeat source opens still require their own observations.

The focused test and cold-records suite passed 42 tests. Git diff checks passed.
