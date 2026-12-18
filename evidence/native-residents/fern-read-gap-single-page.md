# Read a journal gap in one page

A staged, verified Git journal with 401 new entries exercised the fixed
resident mailbox. Reading the first 400 entries took one call and 21,095
response bytes with a 400-event limit, versus eight calls and 24,595 bytes
with a 50-event limit. The first four baseline calls covered 200 entries
and used 12,191 bytes. Counts include the client's pretty-printed JSON and
trailing newline. These are staged payload sizes. No live pickup time
was measured.

Both paths returned the same lines and exact sequence coverage. The next
mailbox read returned the final entry, and a direct raw read from an
explicit cursor inside the gap returned the exact suffix. The saved sleep
cursor stayed unchanged. The 501-event request was refused. A large
forward read combines slices only at a matching verified head. Tail,
filtered and digest reads retain their existing limits.

All six tests in tests.test_mailbox_read_kinds passed. The candidate
awaits independent integration and installation.
